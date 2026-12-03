#!/bin/sh
# Test fuer lib/moduldienst.sh (DESIGN 5v, Punkt 4b).
#
# Geprueft wird, was schiefgehen kann: dass ein zweiter Lauf etwas anfasst,
# dass ein Dienst ohne Unit-Neuerung neu gestartet wird, dass der Rueckbau
# einen fremden Nutzer loescht. Alles mit Attrappen -- `systemctl` und
# `useradd` als Shell-Funktionen, wie in test-gateway.sh.
#
# Aufruf: sh installer/tests/test-moduldienst.sh   (rc 0 = alles gut)

set -u

_HERE="$(cd "$(dirname "$0")/.." && pwd)"
W="${CHIMERA_TESTDIR:-$(mktemp -d)}"
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'kein Testverzeichnis\n'
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() {
	if [ "$2" = "$3" ]; then ok "$1"
	else bad "$1 -- erwartet '$3', bekam '$2'"; fi
}
hat() {
	if grep -qF -- "$3" "$2" 2>/dev/null; then ok "$1"
	else bad "$1 -- '$3' fehlt in $2"; fi
}
hat_nicht() {
	if grep -qF -- "$3" "$2" 2>/dev/null; then bad "$1 -- '$3' kam vor"
	else ok "$1"; fi
}

printf '=== Modul-Dienste (lib/moduldienst.sh) ===\n'

feld() {
	F="$W/$1"; R="$F/root"
	mkdir -p "$R/etc/systemd/system" "$R/opt/chimera/state" "$R/run/chimera"
	: >"$F/spur"; : >"$F/nutzer"; : >"$F/manifest"
	printf 'aus\n' >"$F/aktiv"
}

# $1 = Unterverzeichnis, $2.. = Funktion
lauf() {
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		CHIMERA_MANIFEST="$F/manifest"; export CHIMERA_MANIFEST
		CHIMERA_LOG_DIR="$F/log"; CHIMERA_LOGFILE=""
		CHIMERA_STEP="35-moduldienst"; export CHIMERA_STEP
		CHIMERA_MODUL_SOCKET_DIR="/run/chimera"; export CHIMERA_MODUL_SOCKET_DIR
		. "$_HERE/lib/common.sh"
		. "$_HERE/lib/manifest.sh"
		. "$_HERE/lib/moduldienst.sh"

		systemctl() {
			printf 'systemctl %s\n' "$*" >>"$F/spur"
			case "$1" in
				# Der Zustand wird AUSGEGEBEN, nicht nur der Exitcode:
				# `[ "$(systemctl is-active ...)" = active ]` liest den Text.
				is-active) _z="$(cat "$F/aktiv")"; printf '%s\n' "$_z"; [ "$_z" = active ] ;;
				start)     printf 'active\n' >"$F/aktiv" ;;
				disable)   printf 'aus\n' >"$F/aktiv" ;;
				*)         return 0 ;;
			esac
		}
		groupadd() { printf 'groupadd %s\n' "$*" >>"$F/spur"; printf '%s\n' "$*" >>"$F/gruppen"; }
		usermod() { printf 'usermod %s\n' "$*" >>"$F/spur"; }
		getent() {
			# Nur die Gruppe, um die es hier geht.
			[ "$1" = group ] && grep -q 'chimera-modul' "$F/gruppen" 2>/dev/null
		}
		useradd() {
			printf 'useradd %s\n' "$*" >>"$F/spur"
			# ${!#} ist bash; in ash (BusyBox) bricht das die Subshell ab.
			eval "_u=\${$#}"
			printf '%s\n' "$_u" >>"$F/nutzer"
		}
		userdel() {
			printf 'userdel %s\n' "$*" >>"$F/spur"
			[ "${HEMMUNG:-}" = userdel ] && return 0
			grep -vx "$1" "$F/nutzer" >"$F/nutzer.neu" 2>/dev/null || true
			mv "$F/nutzer.neu" "$F/nutzer"
		}
		id() {
			if [ "$1" = -u ] && [ -n "${2:-}" ]; then grep -qx "$2" "$F/nutzer"
			else echo 0; fi
		}
		sleep() { :; }

		"$@" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
}

# --- 1. Erstlauf ----------------------------------------------------------
feld erst
printf 'chimera-gateway\n' >>"$F/nutzer"   # der Gateway-Nutzer existiert schon
printf '[Service]\nExecStart=/opt/chimera/web/module/zusatz/dienst\nUser=chimera-modul-zusatz\n' >"$F/zusatz.service"
lauf moduldienst_anlegen zusatz "$F/zusatz.service"
check "Erstlauf rc 0" "$(cat "$F/rc")" 0
hat "Nutzer angelegt" "$F/spur" "useradd --system --user-group --no-create-home"
hat "Nutzer im Manifest" "$F/manifest" "chimera-modul-zusatz"
hat "Unit eingeschaltet" "$F/spur" "systemctl enable chimera-modul-zusatz.service"
[ -f "$R/etc/systemd/system/chimera-modul-zusatz.service" ] \
	&& ok "Unit liegt im Systemverzeichnis" || bad "Unit fehlt"
hat "daemon-reload nach dem Schreiben" "$F/spur" "systemctl daemon-reload"
# Rechte: die gemeinsame Gruppe traegt den Socket-Zugriff. Ohne sie kaeme
# das Gateway nicht an den Socket, und ohne Trennung kaeme jeder dran.
hat "Gruppe angelegt" "$F/spur" "groupadd --system chimera-modul"
hat "Gruppe im Manifest" "$F/manifest" "chimera-modul"
hat "Gateway in die Gruppe aufgenommen" "$F/spur" "usermod -aG chimera-modul chimera-gateway"

# --- 2. Zweiter Lauf ist idempotent ---------------------------------------
# Der eigentliche Punkt: nichts anfassen, nichts neu starten.
: >"$F/spur"
lauf moduldienst_anlegen zusatz "$F/zusatz.service"
check "Zweiter Lauf rc 0" "$(cat "$F/rc")" 0
hat_nicht "kein zweiter useradd" "$F/spur" "useradd"
hat_nicht "kein zweites daemon-reload" "$F/spur" "systemctl daemon-reload"
hat_nicht "kein Neustart eines laufenden Dienstes" "$F/spur" "systemctl start"
hat "sagt, dass nichts zu tun war" "$F/aus" "unveraendert"

# --- 3. Geaenderte Unit wird geschrieben ----------------------------------
feld aenderung
: >"$F/aktiv"
printf '[Service]\nExecStart=/alt\nUser=chimera-modul-zusatz\n' >"$F/zusatz.service"
lauf moduldienst_anlegen zusatz "$F/zusatz.service"
printf '[Service]\nExecStart=/neu\nUser=chimera-modul-zusatz\n' >"$F/zusatz.service"
: >"$F/spur"
lauf moduldienst_anlegen zusatz "$F/zusatz.service"
check "geaenderte Unit rc 0" "$(cat "$F/rc")" 0
hat "Unit neu geschrieben" "$F/aus" "Unit geschrieben"
hat "daemon-reload nach Aenderung" "$F/spur" "systemctl daemon-reload"
hat "/neu steht jetzt drin" "$R/etc/systemd/system/chimera-modul-zusatz.service" "/neu"

# --- 4. Rueckbau ----------------------------------------------------------
feld rueckbau
printf '[Service]\nExecStart=/x\n' >"$F/zusatz.service"
printf 'chimera-modul-zusatz\n' >>"$F/nutzer"
mkdir -p "$R/etc/systemd/system"
printf '[Service]\nExecStart=/x\n' >"$R/etc/systemd/system/chimera-modul-zusatz.service"
printf '2026-01-01T00:00:00\t35-moduldienst\tnutzer\tchimera-modul-zusatz\tsystem\n' >"$F/manifest"
printf 'active\n' >"$F/aktiv"
lauf moduldienst_rueckbau zusatz
check "Rueckbau rc 0" "$(cat "$F/rc")" 0
[ -f "$R/etc/systemd/system/chimera-modul-zusatz.service" ] \
	&& bad "Unit blieb liegen" || ok "Unit entfernt"
hat "Dienst angehalten" "$F/spur" "systemctl disable --now chimera-modul-zusatz.service"
if grep -qx 'chimera-modul-zusatz' "$F/nutzer"; then bad "Nutzer blieb"; else ok "Nutzer entfernt"; fi

# --- 5. Rueckbau: userdel traegt nicht -> Befund -------------------------
feld rueckbau-bleibt
printf 'chimera-modul-zusatz\n' >>"$F/nutzer"
printf '2026-01-01T00:00:00\t35-moduldienst\tnutzer\tchimera-modul-zusatz\tsystem\n' >"$F/manifest"
printf '[Service]\nExecStart=/x\n' >"$R/etc/systemd/system/chimera-modul-zusatz.service"
HEMMUNG=userdel lauf moduldienst_rueckbau zusatz
check "userdel traegt nicht: rc 1" "$(cat "$F/rc")" 1
hat "Befund benannt" "$F/aus" "Nutzer blieb"

# --- 6. Fremder Nutzer bleibt --------------------------------------------
# Regel 5e: nur entfernen, was wir angelegt haben.
feld fremd
printf 'chimera-modul-zusatz\n' >>"$F/nutzer"
printf '[Service]\nExecStart=/x\n' >"$R/etc/systemd/system/chimera-modul-zusatz.service"
: >"$F/manifest"
lauf moduldienst_rueckbau zusatz
check "fremder Nutzer: rc 0" "$(cat "$F/rc")" 0
if grep -qx 'chimera-modul-zusatz' "$F/nutzer"; then ok "fremder Nutzer bleibt"; else bad "fremder Nutzer geloescht"; fi
hat "Grund genannt" "$F/aus" "war vor Chimera da"

printf '\nErgebnis: %s ok, %s fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ] || exit 1
