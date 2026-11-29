#!/bin/sh
# Gegenprobe zu test-neustart-knopf.sh: je eine Zusage der Kapsel
# verfaelschen, der Test muss an der erwarteten Stelle rot werden.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/neustart_knopf.sh"
TEST="$HERE/tests/test-neustart-knopf.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-ns-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe Neustart-Knopf ===\n'

if CHIMERA_NEUSTART_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
	head -5 "$G/basis.txt"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_NEUSTART_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -q "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"
		grep 'FAIL' "$G/$1.txt" | head -3 || true
	fi
}

# M1: ohne Programm trotzdem Einheiten schreiben -- der Knopf zeigte ins Leere.
mutation ohne-programm-trotzdem \
	's|^\tif \[ ! -x "\$(rootpath "\$NEUSTART_PROGRAMM")" \]; then$|\tif false; then|' \
	"ohne Programm: rc 2"

# M2: Welt-erreichbarer Socket -- jeder duerfte klicken.
mutation socket-weltweit \
	's|^SocketMode=0660$|SocketMode=0777|' \
	"Socket ist gruppenlesbar, nicht weltweit"

# M3: Missbrauchsbremse vergessen -- der Knopf wird zur Waffe.
mutation ohne-bremse \
	's|^StartLimitBurst=3$|StartLimitBurst=0|' \
	"Missbrauchsbremse steht in der Unit"

# M4: nicht idempotent -- jeder Lauf laedt neu und startet Sockets um.
mutation nicht-idempotent \
	's|^\tif \[ -f "\$1" \] && \[ "\$(cat "\$1")" = "\$2" \]; then$|\tif false; then|' \
	"zweiter Lauf: kein daemon-reload"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
