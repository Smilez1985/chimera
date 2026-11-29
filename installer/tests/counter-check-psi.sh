#!/bin/sh
# Gegenprobe zu test-psi.sh (Regel 9): je eine Zusage von lib/cmdline.sh
# verfaelschen, der Test muss an der erwarteten Stelle rot werden.
#
# Die Datei ist eine Bootdatei -- die Zusagen, um die es hier geht, sind
# genau die, die einen Start verhindern koennen: gesichert, idempotent,
# mehrzeilig nicht angefasst, wortweise geprueft, nachgelesen.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/cmdline.sh"
TEST="$HERE/tests/test-psi.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-psi-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe PSI ===\n'

if CHIMERA_CMDLINE_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
	head -5 "$G/basis.txt"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_CMDLINE_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -Fq "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"
		grep 'FAIL' "$G/$1.txt" | head -3 || true
	fi
}

# M1: ohne Sicherung geschrieben -- der Rueckweg ist dann nur eine Behauptung.
mutation ohne-sicherung \
	's#^\tif ! backup_file "\$(rootpath "\$_ei_datei")"; then$#\tif false; then#' \
	"eine Sicherung angelegt"

# M2: Idempotenz weg -- jeder Lauf haengt das Wort noch einmal an.
mutation nicht-idempotent \
	's#| grep -qx "\$CMDLINE_PSI_WORT"#| false#' \
	"zweiter Lauf: Wort nur einmal"

# M3: mehrzeilige Bootdatei wird angefasst -- aus zwei Zeilen wird eine.
# (Die eckigen Klammern muessen maskiert werden, sonst liest sed sie als
# Zeichenklasse -- die Mutation griffe dann gar nicht, und die Gegenprobe
# meldete "Test blieb gruen", obwohl nichts veraendert wurde.)
mutation mehrzeilig-angefasst \
	's#^\t\[ "\$(grep -c . "\$1" 2>/dev/null || true)" = 1 \] || return 1$#\t[ 1 = 1 ] || return 1#' \
	"mehrzeilig: rc 2"

# M4: Teilstring statt Wort -- "nopsi=1" gilt als gesetzt, psi bleibt aus.
mutation teilstring \
	's#| grep -qx "\$CMDLINE_PSI_WORT"#| grep -q "$CMDLINE_PSI_WORT"#' \
	"nopsi=1: psi=1 wird ergaenzt"

# M5: das Wort vorne anhaengen statt hinten -- der bestehende Inhalt muesste
# Zeichen fuer Zeichen vorne stehen bleiben.
mutation wort-vorne \
	's#^\t_ei_neu="\$_ei_alt \$CMDLINE_PSI_WORT"$#\t_ei_neu="$CMDLINE_PSI_WORT $_ei_alt"#' \
	"alter Inhalt bleibt vorne stehen"

# M6: nach dem Schreiben nicht mehr nachgelesen (stiller Erfolg). Faellt nur
# mit der Fehlereinspeisung im Test auf -- deshalb gibt es sie.
mutation ohne-nachweis \
	's#^\tif \[ "\$_ei_ist" != "\$_ei_neu" \]; then$#\tif false; then#' \
	"Schreibfehler: erkannt und benannt"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
