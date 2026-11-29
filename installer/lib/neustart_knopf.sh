#!/bin/sh
# shellcheck shell=sh
# Chimera -- der Neustart-Knopf als Kapsel (Modul 32).
#
# **Was hier entsteht:** je Dienst ein eigener Unix-Socket unter
# `/run/chimera/neustart/`, root-eigen, Modus 0660, Gruppe `chimera-tor`.
# Wer sich mit dem Socket **verbindet**, loest genau einen Befehl aus --
# es wird nichts gesendet, nichts gelesen, nichts ausgewertet. Der Befehl
# steht in der root-eigenen `.service`-Einheit und lautet immer
# `/opt/chimera/bin/chimera-neustart <dienst>.service`.
#
# **Warum so und nicht anders** (smilez, 29.11.2026: *"der Button macht genau
# diesen Befehl ... nicht moeglich, das im laufenden Betrieb umzumappen"*):
#   - Kein Skript, keine Datei mit Inhalt, kein freier Text: der Endpunkt IST
#     der Befehl.
#   - Die Zuordnung steht **im Binary** (`chimera-neustart`, einkompilierte
#     Liste) **und** in der root-eigenen Unit. Wer sie aendern will, braucht
#     root oder einen Commit.
#   - Kein `setuid`, kein `sudo`: systemd startet das Programm als root.
#   - Missbrauchsbremse ohne Zustandsdatei: `StartLimitBurst` zaehlt systemd.
#
# Der Installer schreibt nur Einheiten; er startet keine Dienste neu.

NEUSTART_DIENSTE="chimera chimera-tor chimera-runner chimera-sohelper"
NEUSTART_PROGRAMM="/opt/chimera/bin/chimera-neustart"
NEUSTART_ORDNER="/run/chimera/neustart"
NEUSTART_EINHEIT_PRAEFIX="chimera-neustart"

neustart_socket_inhalt() { # $1 = dienst (kurz)
	cat <<EOF
# Geschrieben vom Chimera-Installer (Modul 32). Nicht von Hand aendern.
[Unit]
Description=Chimera -- Neustart-Knopf fuer $1.service

[Socket]
ListenStream=$NEUSTART_ORDNER/$1.sock
SocketMode=0660
SocketUser=root
SocketGroup=chimera-tor
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
EOF
}

neustart_service_inhalt() { # $1 = dienst (kurz)
	cat <<EOF
# Geschrieben vom Chimera-Installer (Modul 32). Nicht von Hand aendern.
[Unit]
Description=Chimera -- startet $1.service neu (Kapsel, ein Befehl)
# Missbrauchsbremse: systemd zaehlt selbst, das Programm braucht keine Datei.
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=oneshot
ExecStart=$NEUSTART_PROGRAMM $1.service
ProtectHome=yes
PrivateTmp=yes
EOF
}

# Eine Datei nur schreiben, wenn sie anders ist. Ausgabe: "neu" | "gleich".
_neustart_datei() { # $1 realer Pfad, $2 Inhalt
	if [ -f "$1" ] && [ "$(cat "$1")" = "$2" ]; then
		printf 'gleich'
		return 0
	fi
	if ! printf '%s\n' "$2" | write_atomic "$1"; then
		return 1
	fi
	printf 'neu'
}

# rc 0 in Ordnung (auch: nichts zu tun), 1 Befund, 2 abgebrochen.
neustart_knopf_einrichten() {
	if [ ! -x "$(rootpath "$NEUSTART_PROGRAMM")" ]; then
		err "$NEUSTART_PROGRAMM fehlt oder ist nicht ausfuehrbar -- ohne das Programm kein Knopf."
		return 2
	fi

	# Der Socket-Ordner: root darf schreiben, die Gruppe chimera-tor auch
	# (dort liegen die Sockets). 0750 -- hineinsehen soll nur, wer klickt.
	_ordner="$(rootpath "$NEUSTART_ORDNER")"
	if is_dry_run; then
		info "[wuerde] $NEUSTART_ORDNER anlegen (0750 root:chimera-tor)"
	else
		mkdir -p "$_ordner" || { err "Ordner nicht anlegbar: $NEUSTART_ORDNER"; return 2; }
		chmod 0750 "$_ordner" 2>/dev/null || true
	fi

	_aend=0
	for _d in $NEUSTART_DIENSTE; do
		_sock="$(rootpath "/etc/systemd/system/$NEUSTART_EINHEIT_PRAEFIX-$_d.socket")"
		_serv="$(rootpath "/etc/systemd/system/$NEUSTART_EINHEIT_PRAEFIX-$_d.service")"
		_soll_s="$(neustart_socket_inhalt "$_d")"
		_soll_v="$(neustart_service_inhalt "$_d")"
		if is_dry_run; then
			info "[wuerde] $NEUSTART_EINHEIT_PRAEFIX-$_d.socket/.service pruefen"
			continue
		fi
		case "$(_neustart_datei "$_sock" "$_soll_s")" in
			neu) info "$NEUSTART_EINHEIT_PRAEFIX-$_d.socket geschrieben"; _aend=1 ;;
			gleich) : ;;
			*) err "$_sock nicht schreibbar"; return 2 ;;
		esac
		case "$(_neustart_datei "$_serv" "$_soll_v")" in
			neu) info "$NEUSTART_EINHEIT_PRAEFIX-$_d.service geschrieben"; _aend=1 ;;
			gleich) : ;;
			*) err "$_serv nicht schreibbar"; return 2 ;;
		esac
	done

	is_dry_run && return 0

	if [ "$_aend" = 0 ]; then
		info "Neustart-Knoepfe stehen schon -- nichts zu tun."
	else
		# Nachsehen, nicht glauben: erst nach dem Schreiben neu laden.
		if ! systemctl daemon-reload; then
			err "daemon-reload gescheitert."
			return 1
		fi
	fi

	_fehler=0
	for _d in $NEUSTART_DIENSTE; do
		systemctl enable --now "$NEUSTART_EINHEIT_PRAEFIX-$_d.socket" >/dev/null 2>&1 || {
			err "$NEUSTART_EINHEIT_PRAEFIX-$_d.socket nicht aktiviert"; _fehler=1; continue; }
		if ! systemctl is-active --quiet "$NEUSTART_EINHEIT_PRAEFIX-$_d.socket"; then
			err "$NEUSTART_EINHEIT_PRAEFIX-$_d.socket ist nicht aktiv"; _fehler=1
		fi
	done
	[ "$_fehler" = 0 ] || return 1
	info "Neustart-Knoepfe aktiv ($NEUSTART_DIENSTE)."
	return 0
}

# Rueckbau: Sockets stoppen und abmelden, Einheiten entfernen.
neustart_knopf_rueckbau() {
	_fehler=0
	# Erst nachsehen, ob ueberhaupt etwas da ist: ohne Einheiten gibt es
	# nichts zurueckzubauen, und dann wird auch kein systemctl gerufen
	# (ein Befund ohne Gegenstand waere ein Fehlalarm -- im Rueckbau-Test
	# genau so aufgetreten, 29.11.2026).
	_da=0
	for _d in $NEUSTART_DIENSTE; do
		[ -f "$(rootpath "/etc/systemd/system/$NEUSTART_EINHEIT_PRAEFIX-$_d.socket")" ] && _da=1
	done
	if [ "$_da" = 0 ]; then
		info "Keine Neustart-Knoepfe eingerichtet -- nichts zurueckzubauen."
		return 0
	fi
	for _d in $NEUSTART_DIENSTE; do
		_e="$NEUSTART_EINHEIT_PRAEFIX-$_d"
		if is_dry_run; then
			info "[wuerde] $_e.socket stoppen, abmelden, Dateien entfernen"
			continue
		fi
		systemctl disable --now "$_e.socket" >/dev/null 2>&1 || true
		rm -f "$(rootpath "/etc/systemd/system/$_e.socket")" \
		      "$(rootpath "/etc/systemd/system/$_e.service")" || _fehler=1
	done
	is_dry_run && return 0
	systemctl daemon-reload || _fehler=1
	rmdir "$(rootpath "$NEUSTART_ORDNER")" 2>/dev/null || true
	info "Neustart-Knoepfe entfernt."
	return "$_fehler"
}
