#!/bin/sh
# Gegenprobe zu test-tailscale-grenze.sh (Regel 9): je eine Zusage von
# lib/tailscale_grenze.sh verfaelschen, der Test muss an der erwarteten
# Stelle rot werden.
#
# Die Zusagen hier sind: nichts tun ohne Einheit, idempotent bleiben (kein
# Neustart, wenn schon gesetzt), die Grenze wirklich nachweisen, und beim
# Rueckbau wirklich aufraeumen.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/tailscale_grenze.sh"
TEST="$HERE/tests/test-tailscale-grenze.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-ts-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe tailscaled-Grenze ===\n'

if CHIMERA_TAILSCALE_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
	head -5 "$G/basis.txt"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_TAILSCALE_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -q "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"
		grep 'FAIL' "$G/$1.txt" | head -3 || true
	fi
}

# M1: auch ohne Einheit schreiben -- auf einem Geraet ohne tailscale entsteht
# ein Drop-in, den niemand liest.
mutation ohne-einheit-trotzdem \
	's|^\tif ! ts_einheit_da; then$|\tif false; then|' \
	"ohne Einheit: nichts geschrieben"

# M2: Idempotenz weg -- jeder Lauf startet tailscaled neu und kappt das Tailnet.
mutation nicht-idempotent \
	's|^\tif \[ -f "\$_ts_pfad" \] && \[ "\$(cat "\$_ts_pfad")" = "\$_ts_soll" \]; then$|\tif false; then|' \
	"zweiter Lauf: kein systemctl-Aufruf"

# M3: nicht nachsehen, ob der Dienst die Grenze wirklich traegt.
mutation ohne-nachweis \
	's|^\tcase "\$_ts_umg" in$|\tcase "GOMEMLIMIT=40MiB" in|' \
	"ohne Umgebung im Dienst: rc 1"

# M4: Rueckbau laesst den Drop-in liegen.
mutation rueckbau-loscht-nicht \
	's|^\tif ! rm -f "\$_ts_pfad"; then$|\tif false; then|' \
	"Rueckbau: Drop-in weg"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
