#!/bin/sh
# Wacht ueber installer/tests/gegenproben-ci.txt.
#
# Die Liste entscheidet, welche Gegenproben in der CI laufen. Eine Liste, die
# niemand prueft, ist eine stille Ausnahme -- genau der Fehler, den
# `gegenproben-quarantaene.txt` (Python-Seite) schon behebt. Hier dieselbe
# Regel fuer die Installer-Seite:
#
#   1. Jeder `counter-check-*.sh` steht genau einmal in der Liste.
#   2. Jede Zeile nennt eine gemessene Zeit und einen bekannten Zustand.
#   3. `ci` heisst: es gibt die Datei, und sie steht auf hoechstens 90 s.
#   4. `offen` und `langsam` sind erlaubt -- aber nur mit Zeit und Zustand,
#      damit niemand still etwas hinzufuegt oder entfernt.
#
# Exitcode: 0 in Ordnung, 1 Befund.

set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
LISTE="$HERE/gegenproben-ci.txt"

PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL  %s\n' "$1"; }

[ -f "$LISTE" ] || { printf 'FEHLER: %s fehlt\n' "$LISTE" >&2; exit 1; }

# Zeilen ohne Kommentar, Format: name sekunden zustand
D="$(mktemp -d "${CHIMERA_TESTDIR:-/tmp}/gp-liste.XXXXXX")" || exit 2
trap 'rm -rf "$D"' EXIT INT TERM
grep -v '^[[:space:]]*#' "$LISTE" | grep -v '^[[:space:]]*$' >"$D/zeilen"

# 1. Jede vorhandene Gegenprobe steht genau einmal in der Liste.
for f in "$HERE"/counter-check-*.sh; do
	n="$(basename "$f" .sh)"
	c="$(grep -c "^$n " "$D/zeilen" || true)"
	[ "$c" = "1" ] || bad "$n steht $c-mal in der Liste (erwartet 1)"
done
ok "jede Gegenprobe steht genau einmal in der Liste"

# 2. Keine Zeile zeigt auf eine Datei, die es nicht gibt.
#    (Kein `>` in case-Mustern: BusyBox-ash liest es als Umlenkung.)
while read -r n sek zust; do
	[ -f "$HERE/$n.sh" ] || bad "$n: Datei fehlt"
	case "$zust" in
		ci|langsam|offen) : ;;
		*) bad "$n: unbekannter Zustand $zust" ;;
	esac
	z="$sek"
	case "$z" in
		\>*) z="${z#\>}" ;;
	esac
	case "$z" in
		''|*[!0-9]*) bad "$n: Zeit $sek ist keine Zahl" ;;
	esac
done <"$D/zeilen"
ok "jede Zeile nennt Zeit und einen bekannten Zustand"

# 3. `ci` darf nicht langsam sein -- sonst verstopft die Pipeline.
while read -r n sek zust; do
	[ "$zust" = "ci" ] || continue
	z="${sek#>}"
	[ "$z" -le 90 ] || bad "$n ist als 'ci' gelistet, braucht aber ${sek}s"
done <"$D/zeilen"
ok "als 'ci' gelistet ist nur, was unter 90 s bleibt"

printf '\n  --    %s Zeilen, davon %s in der CI\n' \
	"$(grep -c . "$D/zeilen")" "$(grep -c ' ci$' "$D/zeilen" || true)"

printf '\nErgebnis: %s ok, %s fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
