#!/bin/sh
# shellcheck shell=sh
# Chimera -- Speichergrenze fuer tailscaled (Modul 31).
#
# **Warum:** `tailscaled` ist Go, und der Go-Heap waechst grosszuegig, solange
# ihn niemand bremst. Auf dem Pi mit 462 MB war er mit **42,6 MB RSS** der
# zweitgroesste Posten nach dem Python-Dienst -- vor systemd, journald und
# allem anderen. Mit `GOMEMLIMIT` und einem kleineren `GOGC` sinkt er auf
# **37,8 MB** (gemessen 29.11.2026, nach 3 Minuten stabil).
#
# Das ist eine **Geraeteeinstellung**, keine Projektdatei: sie gehoert in einen
# Installer-Schritt, sonst ist sie beim naechsten Neuaufsetzen weg (genau das
# war sie bis zum 29.11. -- von Hand in `/etc/systemd/system/...` gesetzt).
#
# **Idempotent:** Steht der Drop-in schon mit demselben Inhalt, wird nichts
# geschrieben und nichts neu gestartet. Ein Neustart von `tailscaled` kappt
# kurz das Tailnet -- das darf nicht bei jedem Installerlauf passieren.
#
# Was der Schritt NICHT tut: Tailscale installieren. Fehlt die Einheit, ist
# nichts zu tun (und das wird gesagt, nicht verschwiegen).

TS_EINHEIT="tailscaled.service"
TS_DROPIN_DIR="/etc/systemd/system/tailscaled.service.d"
TS_DROPIN="$TS_DROPIN_DIR/gomemlimit.conf"

# Der Inhalt, den der Installer setzt. Eine Zeile je Zutat, damit der
# Vergleich mit der Datei (unten) Zeichen fuer Zeichen aufgeht.
ts_dropin_inhalt() {
	cat <<'EOF'
[Service]
# Gesetzt vom Chimera-Installer (Modul 31), 29.11.2026.
# Gemessen am Pi: 42,6 MB RSS ohne Grenze -> 37,8 MB mit dieser Grenze.
# Von Hand aendern ist erlaubt -- der naechste Installerlauf setzt es zurueck.
Environment=GOMEMLIMIT=40MiB
Environment=GOGC=40
EOF
}

# Ist die Einheit ueberhaupt da? Ohne tailscaled gibt es nichts zu begrenzen.
ts_einheit_da() {
	[ -f "$(rootpath "/etc/systemd/system/$TS_EINHEIT")" ] && return 0
	[ -f "$(rootpath "/usr/lib/systemd/system/$TS_EINHEIT")" ] && return 0
	[ -f "$(rootpath "/lib/systemd/system/$TS_EINHEIT")" ] && return 0
	return 1
}

# rc 0 in Ordnung (auch: nichts zu tun), 1 Befund, 2 abgebrochen.
ts_grenze_setzen() {
	if ! ts_einheit_da; then
		info "Kein $TS_EINHEIT auf diesem Geraet -- nichts zu begrenzen."
		return 0
	fi

	_ts_soll="$(ts_dropin_inhalt)"
	_ts_pfad="$(rootpath "$TS_DROPIN")"

	if [ -f "$_ts_pfad" ] && [ "$(cat "$_ts_pfad")" = "$_ts_soll" ]; then
		info "Speichergrenze fuer tailscaled steht schon -- nichts zu tun."
		return 0
	fi

	if is_dry_run; then
		info "[wuerde] $TS_DROPIN anlegen/aktualisieren (GOMEMLIMIT=40MiB, GOGC=40)"
		info "[wuerde] systemctl daemon-reload und tailscaled neu starten"
		return 0
	fi

	_ts_dir="$(rootpath "$TS_DROPIN_DIR")"
	if ! mkdir -p "$_ts_dir"; then
		err "Verzeichnis nicht anlegbar: $TS_DROPIN_DIR"
		return 2
	fi
	# Die Einheit liest ihre Drop-ins als root; 0644 genuegt und ist ehrlich.
	if ! printf '%s\n' "$_ts_soll" | write_atomic "$_ts_pfad"; then
		err "$TS_DROPIN nicht schreibbar."
		return 2
	fi
	chmod 0644 "$_ts_pfad" 2>/dev/null || true
	manifest_record datei "$_ts_pfad" "" 2>/dev/null || true
	info "$TS_DROPIN geschrieben."

	if ! systemctl daemon-reload; then
		err "daemon-reload gescheitert -- die Grenze greift erst beim naechsten Start."
		return 1
	fi
	# Neustart nur, wenn sich wirklich etwas geaendert hat (oben geprueft).
	if ! systemctl restart "$TS_EINHEIT"; then
		err "$TS_EINHEIT nicht neu gestartet -- Grenze greift beim naechsten Start."
		return 1
	fi

	# Nachsehen, nicht glauben: der Dienst muss laufen UND die Variablen tragen.
	if ! systemctl is-active --quiet "$TS_EINHEIT"; then
		err "$TS_EINHEIT laeuft nach dem Neustart nicht."
		return 1
	fi
	_ts_umg="$(systemctl show -p Environment "$TS_EINHEIT" 2>/dev/null)"
	case "$_ts_umg" in
	*GOMEMLIMIT=40MiB*) : ;;
	*) err "$TS_EINHEIT traegt die Grenze nicht ($_ts_umg)."
	   return 1 ;;
	esac
	info "$TS_EINHEIT laeuft mit GOMEMLIMIT=40MiB."
	return 0
}

# Rueckbau: Drop-in weg, Dienst neu starten. rc 0/1/2 wie oben.
ts_grenze_rueckbau() {
	_ts_pfad="$(rootpath "$TS_DROPIN")"
	if [ ! -f "$_ts_pfad" ]; then
		info "Keine Speichergrenze gesetzt -- nichts zurueckzubauen."
		return 0
	fi
	if is_dry_run; then
		info "[wuerde] $TS_DROPIN entfernen und $TS_EINHEIT neu starten"
		return 0
	fi
	if ! rm -f "$_ts_pfad"; then
		err "$TS_DROPIN nicht loeschbar."
		return 2
	fi
	# Leeres Verzeichnis bleibt nicht stehen (sonst sieht es nach Absicht aus).
	rmdir "$(rootpath "$TS_DROPIN_DIR")" 2>/dev/null || true
	systemctl daemon-reload || true
	if ts_einheit_da; then
		systemctl restart "$TS_EINHEIT" || {
			warn "$TS_EINHEIT nicht neu gestartet -- Grenze faellt beim naechsten Start."
			return 1
		}
	fi
	info "$TS_DROPIN entfernt, $TS_EINHEIT neu gestartet."
	return 0
}
