#!/bin/sh
# Gegenprobe zu test-temp.sh (Regel 9): je eine Zusage von lib/bootcfg.sh
# verfaelschen, der Test muss an der erwarteten Stelle rot werden.
#
# Die Datei ist eine Bootdatei mit 97 Zeilen -- die Zusagen hier sind:
# zeilenweise arbeiten, nur aktive Zeilen zaehlen, genau eine ersetzen,
# vorher sichern, den alten Wert festhalten, nachlesen.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/bootcfg.sh"
TEST="$HERE/tests/test-temp.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-temp-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe temp_limit ===\n'

if CHIMERA_BOOTCFG_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
	head -5 "$G/basis.txt"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_BOOTCFG_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -Fq "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"
		grep 'FAIL' "$G/$1.txt" | head -3 || true
	fi
}

# M1: auskommentierte Zeilen zaehlen mit -- "steht schon" wird nie erkannt.
mutation kommentar-zaehlt \
	's|z ~ "\^\[ \\t\]\*" k "="|z ~ "^\#*[ \\t]*" k "="|' \
	"Kommentar bleibt, aktive Zeile kommt dazu"

# M2: mehrere aktive Zeilen als eine behandeln -- die erste wird ersetzt,
# obwohl unklar ist, welche gilt.
mutation mehrere-als-eine \
	's#^\t\[ -z "\$_ts_l" \] || _ts_n=.*$#\t_ts_n=1#' \
	"mehrere Zeilen: rc 2"

# M3: ohne Sicherung schreiben -- der Rueckweg waere nur eine Behauptung.
mutation ohne-sicherung \
	's#^		if ! backup_file "\$_ts_pfad"; then$#		if false; then#' \
	"Sicherung angelegt"

# M4: alten Wert nicht festhalten -- der Rueckbau muesste raten.
mutation altwert-nicht-vermerkt \
	's#^		manifest_record zeile_getauscht "\$_ts_pfad" "alt:\$_ts_alt" || {$#		true || {#' \
	"alter Wert steht nicht im Manifest"

# M5: angehaengte Zeile nicht als "neu:" vermerken -- der allgemeine
# Rueckbau liesse sie stehen.
mutation anhaengen-ohne-vermerk \
	's#^		manifest_line "\$_ts_pfad" "\$BOOTCFG_KEY=\$_ts_soll" || {$#		true || {#' \
	"ohne Zeile: angehaengt"

# M6: nach dem Schreiben nicht nachgelesen (stiller Erfolg).
mutation ohne-nachweis \
	's#^	if \[ "\$_ts_ist_n" != 1 \] || \[ "\$(bootcfg_wert "\$_ts_ist")" != "\$_ts_soll" \]; then$#	if false; then#' \
	"Schreibfehler: rc 1"

# M7: Rueckbau loescht die Zeile statt den alten Wert einzusetzen.
mutation rueckbau-loescht \
	"s#NR == nr { print alt; next } { print }#NR == nr { next } { print }#" \
	"Rueckbau: Datei wie vorher"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
