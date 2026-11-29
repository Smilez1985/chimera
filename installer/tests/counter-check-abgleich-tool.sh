#!/bin/sh
# Gegenprobe zu test-abgleich-tool.sh (Regel 9): je eine Zusage von
# tools/abgleich.sh verfaelschen, der Test muss an der erwarteten Stelle
# rot werden. Ein Test, der auch mit kaputtem Werkzeug gruen bleibt, misst
# nur, dass das Skript laeuft.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
TOOL="$HERE/../tools/abgleich.sh"
TEST="$HERE/tests/test-abgleich-tool.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo "kein brauchbares Testverzeichnis"; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-abgleich-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe Abgleich-Werkzeug ===\n'

if CHIMERA_ABGLEICH_TOOL="$TOOL" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
	head -5 "$G/basis.txt"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$TOOL" >"$_m"
	if cmp -s "$TOOL" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_ABGLEICH_TOOL="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -Fq "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"
		grep 'FAIL' "$G/$1.txt" | head -3 || true
	fi
}

# M1: alte Zusage -- nur quelle-commit lesen, rust-stand ignoriert.
mutation nur-quelle-commit \
	's#^ZEILE="$(lesen "$RUST_STAND".*$#ZEILE=""#' \
	"rust-stand: Commit gelesen"

# M2: der erwartete Commit wird nicht verglichen (stiller Erfolg).
mutation erwartet-ignoriert \
	's|^if \[ -n "$ERWARTET" \]; then$|if false; then|' \
	"rust-stand, falscher Commit: rc 1"

# M3: rust/-Baum wird nicht gemessen -- das Binary darf dann zu allem passen.
mutation baum-ungeprueft \
	's|^elif \[ ! -d "$RUST_BAUM" \]; then$|elif true; then|' \
	"rust-Baum gleich: gemeldet"

# M4: nur Dateinamen, kein Inhalt -- eine geaenderte Datei faellt nicht auf.
mutation inhalt-egal \
	's#^\t\t_bl_s="$(_summe "$_bl_p")" || exit 1$#\t\t_bl_s=x#' \
	"geaenderter Inhalt: rc 1"

# M5: fehlender Stand wird verschwiegen (kein Befund).
mutation stand-verschwiegen \
	's|^	befund "Kein Stand im Zustand (weder $RUST_STAND noch $STATE lesbar)"$|	:;|' \
	"ohne Zustand + rust/: rc 1"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
