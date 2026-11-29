#!/bin/sh
# Tests fuer lib/neustart_knopf.sh -- die Kapsel fuer den Neustart-Knopf
# (Modul 32).
#
# Geprueft wird die echte Bibliothek in einer erfundenen Wurzel; `systemctl`
# ist eine Attrappe, die ihre Aufrufe in eine Spur schreibt. Das echte
# /etc bleibt unberuehrt.
#
# CHIMERA_NEUSTART_LIB ueberstimmt die Bibliothek (counter-check-neustart.sh).

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
export HERE
LIB="${CHIMERA_NEUSTART_LIB:-$HERE/lib/neustart_knopf.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-neustart.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 -- erwartet '$3', bekam '$2'"; fi; }
hat() { if printf '%s' "$2" | grep -qF -- "$3"; then ok "$1"; else bad "$1 -- '$3' fehlt in: $2"; fi; }
hatnicht() { if printf '%s' "$2" | grep -qF -- "$3"; then bad "$1 -- '$3' steht doch drin"; else ok "$1"; fi; }

printf '=== Neustart-Knopf (lib/neustart_knopf.sh) ===\n'

feld() { # $1 Name, $2 = "mit-programm" | "ohne-programm"
	F="$W/$1"; R="$F/root"
	mkdir -p "$R/opt/chimera/state" "$R/etc/systemd/system" "$F"
	if [ "${2:-mit-programm}" = mit-programm ]; then
		mkdir -p "$R/opt/chimera/bin"
		printf '#!/bin/sh\nexit 0\n' >"$R/opt/chimera/bin/chimera-neustart"
		chmod +x "$R/opt/chimera/bin/chimera-neustart"
	fi
	: >"$F/spur"
}

lauf() { # $1 Funktion, $2 Modus (run|dry)
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		CHIMERA_MANIFEST="$R/opt/chimera/state/manifest.tsv"
		CHIMERA_LOG_DIR="$F"; CHIMERA_LOGFILE=""
		CHIMERA_MODE="${2:-run}"; CHIMERA_STEP=32-neustart; export CHIMERA_STEP
		. "$HERE/lib/common.sh"
		. "$HERE/lib/manifest.sh"
		. "$LIB"
		systemctl() {
			printf 'systemctl %s\n' "$*" >>"$F/spur"
			case "$1" in
			is-active) return 0 ;;
			esac
			return 0
		}
		"$1" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
	RC="$(cat "$F/rc")"
	AUS="$(cat "$F/aus")"
}

spur() { cat "$F/spur" 2>/dev/null; }
einheit() { cat "$R/etc/systemd/system/$1" 2>/dev/null; }

# --- 1. Ohne Programm wird nichts angelegt -------------------------------
feld ohne ohne-programm
lauf neustart_knopf_einrichten run
check "ohne Programm: rc 2" "$RC" 2
hat "ohne Programm: benannt" "$AUS" "fehlt oder ist nicht ausfuehrbar"
check "ohne Programm: keine Einheit" "$(einheit chimera-neustart-chimera.socket)" ""

# --- 2. Der Normalfall ---------------------------------------------------
feld norm mit-programm
lauf neustart_knopf_einrichten run
check "Normalfall: rc 0" "$RC" 0
for d in chimera chimera-tor chimera-runner chimera-sohelper; do
	hat "Socket fuer $d" "$(einheit chimera-neustart-$d.socket)" "ListenStream=/run/chimera/neustart/$d.sock"
done
hat "Socket ist gruppenlesbar, nicht weltweit" "$(einheit chimera-neustart-chimera-tor.socket)" "SocketMode=0660"
hat "Socket gehoert der Gruppe chimera-tor" "$(einheit chimera-neustart-chimera-tor.socket)" "SocketGroup=chimera-tor"
hat "Dienst startet genau ein Programm mit EINEM Argument" \
	"$(einheit chimera-neustart-chimera-tor.service)" "ExecStart=/opt/chimera/bin/chimera-neustart chimera-tor.service"
hat "Missbrauchsbremse steht in der Unit" "$(einheit chimera-neustart-chimera-tor.service)" "StartLimitBurst=3"
hat "Sockets aktiviert" "$(spur)" "enable --now chimera-neustart-chimera-tor.socket"

# Die Unit enthaelt KEINE freie Eingabe: kein Platzhalter, kein %i, kein $.
hatnicht "kein Platzhalter in der Unit" "$(einheit chimera-neustart-chimera.service)" "%i"

# --- 3. Idempotent -------------------------------------------------------
: >"$F/spur"
lauf neustart_knopf_einrichten run
check "zweiter Lauf: rc 0" "$RC" 0
hat "zweiter Lauf sagt 'stehen schon'" "$AUS" "stehen schon"
hatnicht "zweiter Lauf: kein daemon-reload" "$(spur)" "daemon-reload"

# --- 4. Trockenlauf ------------------------------------------------------
feld trocken mit-programm
lauf neustart_knopf_einrichten dry
check "Trockenlauf: rc 0" "$RC" 0
check "Trockenlauf: nichts geschrieben" "$(einheit chimera-neustart-chimera.socket)" ""
check "Trockenlauf: kein systemctl" "$(spur)" ""

# --- 5. Rueckbau ---------------------------------------------------------
feld rueck mit-programm
lauf neustart_knopf_einrichten run
check "Rueckbau: erst einrichten" "$RC" 0
: >"$F/spur"
lauf neustart_knopf_rueckbau run
check "Rueckbau: rc 0" "$RC" 0
check "Rueckbau: Socket weg" "$(einheit chimera-neustart-chimera.socket)" ""
hat "Rueckbau: Socket abgemeldet" "$(spur)" "disable --now chimera-neustart-chimera.socket"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
