#!/bin/sh
# Gegenprobe zu test-tmp.sh (Regel 9).
#
# Je eine Zusage von lib/tmp.sh wird in einer Kopie verfaelscht; der Test
# laeuft gegen die Kopie (CHIMERA_TMP_LIB) und muss rot werden, und zwar am
# erwarteten Pruefpunkt. Eine Mutation, die die Datei nicht veraendert, ist
# selbst ein Fehler.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/tmp.sh"
TEST="$HERE/tests/test-tmp.sh"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-tmp-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe /tmp-Deckel ===\n'

if CHIMERA_TMP_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
	tail -5 "$G/basis.txt"
fi

# $1 Name, $2 sed-Ausdruck, $3 erwarteter FAIL-Text
mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then
		bad "$1: Mutation griff nicht (Muster fehlt in lib/tmp.sh)"
		return
	fi
	if CHIMERA_TMP_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -q "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"
		grep 'FAIL' "$G/$1.txt" | head -3
	fi
}

# M1: Die fstab-Zeile wird nicht mehr geaendert (Deckel bleibt Wunsch).
mutation "keine-aenderung" \
	's/"size=" gr "M", \$4)/"size=" gr "M", $4) if (0)/' \
	"tmpfs: eine Zeile fuer /tmp, jetzt mit size=128M"

# M2: Der Nachweis in /proc/mounts faellt weg -- "mount war erfolgreich"
#     gilt dann als Beweis. Genau der stille Erfolg, gegen den der Test da ist.
mutation "ohne-nachweis" \
	's/if \[ "\$_de_jetzt" != "\$_de_soll" \]; then/if false; then/' \
	"ohne Wirkung: rc 1"

# M3: Die Idempotenz faellt weg: jeder Lauf schreibt (und merkt) neu.
mutation "ohne-idempotenz" \
	's/if \[ -n "\$_de_ist" \] \&\& \[ "\$_de_ist" -eq "\$_de_soll" \]; then/if false; then/' \
	"zweiter Lauf: kein remount"

# M4: Der Rueckbau liest das Manifest nicht mehr.
mutation "rueckbau-blind" \
	's/_rb_alt="\$(manifest_list_von fstab "\$CHIMERA_STEP" | cut -f2 | head -n1)"/_rb_alt=""/' \
	"Rueckbau: alte Zeile ist zurueck"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
