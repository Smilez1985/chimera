#!/bin/sh
# Modul-Dienste anlegen und zurueckbauen (DESIGN 5v, Punkt 4b).
#
# **Modular:** Diese Datei macht nur die Systemaufrufe (Nutzer, Unit,
# systemctl, Manifest). *Was* ein Dienst ist, entscheidet das Gateway
# (`chimera-gateway --modul-dienst-plan`) -- dort stehen Freigabepruefung und
# Unit-Pruefung, schon getestet. Hier wird nichts ausgewertet, was ein Modul
# mitbringt; ein zweiter Weg fuer dieselbe Sache waere eine zweite Wahrheit.
#
# **Idempotent:** Ein zweiter Lauf aendert nichts und meldet keinen Fehler.
# Konkret: die Unit wird nur geschrieben, wenn ihr Inhalt abweicht (sonst
# kein `daemon-reload`), ein laufender Dienst wird nicht neu gestartet, ein
# vorhandener Nutzer nicht neu angelegt.
#
# Aufruf: moduldienst_anlegen <name> <fertige-unit-datei>
#         moduldienst_rueckbau <name>
#
# Rueckgabe: 0 in Ordnung, 1 Befund (etwas blieb stehen), 2 abgebrochen.

md_nutzer() { printf 'chimera-modul-%s\n' "$1"; }
md_unit()   { printf 'chimera-modul-%s.service\n' "$1"; }
md_runverz() { printf '%s\n' "${CHIMERA_MODUL_SOCKET_DIR:-/run/chimera}"; }

# Die Unit schreiben, aber nur wenn sie anders ist. $1 Ziel, $2 Quelle.
# Rueckgabe 0 = unveraendert, 1 = geschrieben.
md_unit_schreiben() {
	_ms_ziel="$1"; _ms_quelle="$2"
	if [ -f "$_ms_ziel" ] && cmp -s "$_ms_quelle" "$_ms_ziel"; then
		return 0
	fi
	cp "$_ms_quelle" "$_ms_ziel" || return 2
	return 1
}

moduldienst_anlegen() {
	_md_n="$1"; _md_q="$2"
	_md_u="$(md_unit "$_md_n")"
	_md_b="$(md_nutzer "$_md_n")"
	_md_z="$(rootpath "/etc/systemd/system/$_md_u")"
	_md_befund=0

	if is_dry_run; then
		info "[wuerde] Gruppe chimera-modul sicherstellen, Nutzer $_md_b anlegen,"
		info "[wuerde] Unit $_md_u schreiben, enable --now"
		return 0
	fi

	# 0. Die gemeinsame Gruppe. Sie traegt den Socket-Zugriff: Das Gateway
	#    MUSS den Socket verbinden koennen, und der Socket darf nicht der
	#    ganzen Welt offenstehen. Mitglieder: das Gateway und jeder
	#    Modul-Dienst -- sonst niemand.
	if getent group chimera-modul >/dev/null 2>&1; then
		info "Gruppe vorhanden: chimera-modul"
	else
		have_cmd groupadd || { err "groupadd fehlt -- Gruppe nicht anlegbar."; return 2; }
		groupadd --system chimera-modul || {
			err "Gruppe chimera-modul nicht angelegt."; return 2; }
		info "Gruppe angelegt: chimera-modul"
		manifest_record gruppe chimera-modul system || true
	fi
	# Das Gateway in die Gruppe (idempotent: usermod -aG fuegt nur hinzu).
	if id -u chimera-gateway >/dev/null 2>&1; then
		if ! id -nG chimera-gateway 2>/dev/null | tr ' ' '\n' | grep -qx chimera-modul; then
			usermod -aG chimera-modul chimera-gateway 2>/dev/null || \
				warn "Gateway nicht in die Gruppe aufgenommen -- Sockets bleiben ihm verschlossen."
		fi
	fi

	# 1. Nutzer. Ohne --create-home: ein Dienst braucht kein Heimatverzeichnis,
	#    und ein angelegtes waere ein Rest, den niemand erklaert.
	if id -u "$_md_b" >/dev/null 2>&1; then
		info "Nutzer vorhanden: $_md_b"
	else
		have_cmd useradd || { err "useradd fehlt -- $_md_b nicht anlegbar."; return 2; }
		useradd --system --user-group --no-create-home \
			--shell /usr/sbin/nologin "$_md_b" || {
			err "Nutzer $_md_b nicht angelegt (useradd)."; return 2; }
		info "Nutzer angelegt: $_md_b"
		manifest_record nutzer "$_md_b" system || true
	fi

	# 2. Die Unit. Sie kommt geprueft vom Gateway; hier wird nur kopiert.
	[ -f "$_md_q" ] || { err "Unit-Quelle fehlt: $_md_q"; return 2; }
	md_unit_schreiben "$_md_z" "$_md_q"
	case $? in
		0) info "Unit unveraendert: $_md_u" ;;
		1) info "Unit geschrieben: $_md_u"
		   manifest_record dienst "$_md_u" unit || true
		   if have_cmd systemctl; then
			   systemctl daemon-reload >/dev/null 2>&1 || \
				   warn "daemon-reload schlug fehl."
		   fi ;;
		*) err "Unit nicht schreibbar: $_md_z"; return 2 ;;
	esac

	# 3. Einschalten. `enable` ist idempotent; gestartet wird nur, was nicht
	#    schon laeuft -- ein Neustart bei jedem Lauf waere kein Idempotenz-
	#    gewinn, sondern eine Unterbrechung.
	if have_cmd systemctl; then
		systemctl enable "$_md_u" >/dev/null 2>&1 || {
			warn "systemctl enable $_md_u schlug fehl."; _md_befund=1; }
		if [ "$(systemctl is-active "$_md_u" 2>/dev/null)" != "active" ]; then
			systemctl start "$_md_u" >/dev/null 2>&1 || true
			if [ "$(systemctl is-active "$_md_u" 2>/dev/null)" != "active" ]; then
				warn "laeuft nicht: $_md_u"; _md_befund=1
			fi
		else
			info "laeuft bereits: $_md_u"
		fi
	else
		warn "systemctl fehlt -- $_md_u nur geschrieben, nicht eingeschaltet."
		_md_befund=1
	fi
	return "$_md_befund"
}

moduldienst_rueckbau() {
	_mr_n="$1"
	_mr_u="$(md_unit "$_mr_n")"
	_mr_b="$(md_nutzer "$_mr_n")"
	_mr_z="$(rootpath "/etc/systemd/system/$_mr_u")"
	_mr_befund=0

	if is_dry_run; then
		info "[wuerde] $_mr_u anhalten und entfernen, Nutzer $_mr_b entfernen"
		return 0
	fi

	if have_cmd systemctl; then
		systemctl disable --now "$_mr_u" >/dev/null 2>&1 || true
		systemctl stop "$_mr_u" >/dev/null 2>&1 || true
		if [ "$(systemctl is-active "$_mr_u" 2>/dev/null)" = "active" ]; then
			warn "laeuft noch: $_mr_u"; _mr_befund=1
		fi
	fi
	rm -f "$_mr_z"
	if [ -e "$_mr_z" ]; then
		warn "blieb stehen: $_mr_z"; _mr_befund=1
	fi
	if have_cmd systemctl; then
		systemctl daemon-reload >/dev/null 2>&1 || true
	fi
	# Der Rueckbau raeumt das Socket-Verzeichnis: es gehoert dem Dienst,
	# nicht dem System.
	_rv="$(rootpath "$(md_runverz)/$_mr_n")"
	[ -d "$_rv" ] && rm -rf "$_rv"

	# Nutzer nur entfernen, wenn WIR ihn angelegt haben (Regel 5e).
	if manifest_has_exact nutzer "$_mr_b" system; then
		if ! id -u "$_mr_b" >/dev/null 2>&1; then
			info "schon weg: Nutzer $_mr_b"
		elif have_cmd userdel; then
			userdel "$_mr_b" >/dev/null 2>&1 || true
			if id -u "$_mr_b" >/dev/null 2>&1; then
				warn "Nutzer blieb: $_mr_b"; _mr_befund=1
			else
				info "entfernt: Nutzer $_mr_b"
			fi
		else
			warn "userdel fehlt -- Nutzer $_mr_b bleibt."; _mr_befund=1
		fi
	elif id -u "$_mr_b" >/dev/null 2>&1; then
		info "Nutzer $_mr_b bleibt: er war vor Chimera da."
	fi
	return "$_mr_befund"
}
