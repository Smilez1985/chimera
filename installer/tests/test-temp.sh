#!/bin/sh
# Tests fuer lib/bootcfg.sh -- temp_limit in der Bootkonfiguration (Schritt 29).
#
# Geprueft wird die echte Bibliothek (Regel 9) in einer erfundenen Wurzel:
# die Bootkonfiguration liegt unter $R/boot/firmware/config.txt, das Manifest
# unter $R/opt/chimera/state/manifest.tsv. Das echte /boot bleibt unberuehrt.
#
# Die Datei im Spielfeld ist ein **Ausschnitt der am Pi gemessenen**
# (29.11.2026): Abschnitte, Kommentare, und `temp_limit=65` unter
# "Overclock" -- genau der Fall "steht anders da". Der Text ausserhalb dieser
# Zeile muss Zeichen fuer Zeichen stehen bleiben.
#
# CHIMERA_BOOTCFG_LIB ueberstimmt die Bibliothek (counter-check-temp.sh).

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
export HERE
LIB="${CHIMERA_BOOTCFG_LIB:-$HERE/lib/bootcfg.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-temp.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 -- erwartet '$3', bekam '$2'"; fi; }
hat() { if printf '%s' "$2" | grep -qF -- "$3"; then ok "$1"; else bad "$1 -- '$3' fehlt in: $2"; fi; }

printf '=== temp_limit (lib/bootcfg.sh) ===\n'

# Am Pi gemessener Ausschnitt, mit 65 statt 75.
PI_CONFIG='# Docs: https://www.raspberrypi.com/documentation/computers/config_txt.html
#-------SPI-------------
dtparam=sd_poll_once

#-------Overclock-------
temp_limit=65
initial_turbo=20

#arm_freq=1000
arm_64bit=1'

OHNE_TEMP_LIMIT='# Docs: https://www.raspberrypi.com/documentation/computers/config_txt.html
arm_64bit=1
gpu_mem=64'

feld() { # $1 Name, $2 Inhalt ("" = keine Datei), $3 Pfad
	F="$W/$1"; R="$F/root"
	mkdir -p "$R/opt/chimera/state"
	_p="${3:-/boot/firmware/config.txt}"
	if [ -n "${2:-}" ]; then
		mkdir -p "$R$(dirname "$_p")"
		printf '%s\n' "$2" >"$R$_p"
		cp "$R$_p" "$F/original"
	fi
	: >"$F/spur"
}

lauf() { # $1 Funktion, $2 Modus (run|dry), $3 Stub
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		CHIMERA_MANIFEST="$R/opt/chimera/state/manifest.tsv"
		CHIMERA_LOG_DIR="$F"; CHIMERA_LOGFILE=""
		CHIMERA_MODE="${2:-run}"; CHIMERA_STEP=29-temp; export CHIMERA_STEP
		. "$HERE/lib/common.sh"
		. "$HERE/lib/manifest.sh"
		. "$LIB"
		case "${3:-}" in
			schreibfehler)
				# Fehler einspeisen: schreibt etwas anderes als verlangt.
				write_atomic() { printf 'kaputt\n' >"$1"; } ;;
		esac
		"$1" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
	RC="$(cat "$F/rc")"
	AUS="$(cat "$F/aus")"
}

inhalt() { cat "$R${1:-/boot/firmware/config.txt}" 2>/dev/null; }
anzahl_bak() { ls "$R/boot/firmware"/config.txt.chimera-*.bak 2>/dev/null | wc -l | tr -d ' '; }
aktive() { grep -c '^[ 	]*temp_limit=' "$R/boot/firmware/config.txt" 2>/dev/null || true; }

# --- 1. Der Fall am Pi: 65 steht da, 75 soll gelten -----------------------
feld pi "$PI_CONFIG"
lauf temp_limit_setzen run
check "rc 0" "$RC" 0
check "genau eine aktive Zeile" "$(aktive)" 1
check "Wert ist 75" "$(grep -m1 '^temp_limit=' "$R/boot/firmware/config.txt")" "temp_limit=75"
check "Zeilenanzahl unveraendert" "$(inhalt | wc -l | tr -d ' ')" "$(printf '%s\n' "$PI_CONFIG" | wc -l | tr -d ' ')"
check "Text ausserhalb der Zeile unveraendert" \
	"$(grep -v '^temp_limit=' "$R/boot/firmware/config.txt")" \
	"$(printf '%s\n' "$PI_CONFIG" | grep -v '^temp_limit=')"
hat "Meldung nennt alt und neu" "$AUS" "temp_limit=75 ersetzt"
check "Sicherung angelegt" "$(anzahl_bak)" 1
if grep -q 'zeile_getauscht' "$R/opt/chimera/state/manifest.tsv"; then
	ok "alter Wert steht im Manifest"
else
	bad "alter Wert steht nicht im Manifest"
fi
if grep -q 'alt:temp_limit=65' "$R/opt/chimera/state/manifest.tsv"; then
	ok "Manifest nennt die alte Zeile"
else
	bad "Manifest nennt die alte Zeile nicht"
fi

# --- 2. Idempotent --------------------------------------------------------
lauf temp_limit_setzen run
check "zweiter Lauf: rc 0" "$RC" 0
hat "zweiter Lauf sagt: steht schon" "$AUS" "steht schon"
check "zweiter Lauf: keine zweite Sicherung" "$(anzahl_bak)" 1
check "zweiter Lauf: weiterhin eine aktive Zeile" "$(aktive)" 1

# --- 3. Zeile fehlt: anhaengen, nicht ersetzen ---------------------------
feld ohne "$OHNE_TEMP_LIMIT"
lauf temp_limit_setzen run
check "ohne Zeile: rc 0" "$RC" 0
check "ohne Zeile: angehaengt" "$(grep -m1 '^temp_limit=' "$R/boot/firmware/config.txt")" "temp_limit=75"
check "ohne Zeile: alter Inhalt davor unveraendert" \
	"$(head -n "$(printf '%s\n' "$OHNE_TEMP_LIMIT" | wc -l | tr -d ' ')" "$R/boot/firmware/config.txt")" \
	"$OHNE_TEMP_LIMIT"
if grep -q 'zeile	' "$R/opt/chimera/state/manifest.tsv" && grep -q 'neu:temp_limit=75' "$R/opt/chimera/state/manifest.tsv"; then
	ok "angehaengte Zeile als 'neu:' vermerkt"
else
	bad "angehaengte Zeile nicht als 'neu:' vermerkt"
fi
if grep -q 'zeile_getauscht' "$R/opt/chimera/state/manifest.tsv"; then
	bad "Anhaengen faelschlich als Tausch vermerkt"
else
	ok "Anhaengen nicht als Tausch vermerkt"
fi

# --- 4. Auskommentierte Zeile zaehlt nicht -------------------------------
feld kommtar '#temp_limit=40
arm_64bit=1'
lauf temp_limit_setzen run
check "Kommentar: rc 0" "$RC" 0
check "Kommentar bleibt, aktive Zeile kommt dazu" \
	"$(grep -c 'temp_limit' "$R/boot/firmware/config.txt")" 2
check "Kommentar unveraendert" "$(grep -m1 '^#temp_limit=' "$R/boot/firmware/config.txt")" "#temp_limit=40"
check "aktive Zeile ist 75" "$(grep -m1 '^temp_limit=' "$R/boot/firmware/config.txt")" "temp_limit=75"

# --- 5. Mehrere aktive Zeilen: nicht anfassen ----------------------------
feld mehrere 'temp_limit=65
temp_limit=70'
lauf temp_limit_setzen run
check "mehrere Zeilen: rc 2" "$RC" 2
check "mehrere Zeilen: Datei unberuehrt" "$(inhalt)" 'temp_limit=65
temp_limit=70'
hat "mehrere Zeilen: Grund genannt" "$AUS" "welche gilt, ist nicht zu sagen"
check "mehrere Zeilen: keine Sicherung" "$(anzahl_bak)" 0

# --- 6. Trockenlauf -------------------------------------------------------
feld trocken "$PI_CONFIG"
lauf temp_limit_setzen dry
check "Trockenlauf: rc 0" "$RC" 0
check "Trockenlauf: Datei unveraendert" "$(inhalt)" "$PI_CONFIG"
hat "Trockenlauf sagt, was er taete" "$AUS" "[wuerde]"

# --- 7. Keine Bootkonfiguration ------------------------------------------
feld nichts ''
lauf temp_limit_setzen run
check "ohne Datei: rc 0" "$RC" 0
hat "ohne Datei: benannt" "$AUS" "Keine Bootkonfiguration"

# --- 8. Rueckbau eines ersetzten Werts -----------------------------------
feld rueck "$PI_CONFIG"
lauf temp_limit_setzen run
check "Rueckbau: erst setzen" "$RC" 0
lauf temp_limit_rueckbau run
check "Rueckbau: rc 0" "$RC" 0
check "Rueckbau: Datei wie vorher" "$(inhalt)" "$PI_CONFIG"

# --- 9. Rueckbau einer angehaengten Zeile --------------------------------
feld rueck2 "$OHNE_TEMP_LIMIT"
lauf temp_limit_setzen run
lauf temp_limit_rueckbau run
check "Rueckbau (angehaengt): rc 0" "$RC" 0
check "Rueckbau (angehaengt): Datei wie vorher" "$(inhalt)" "$OHNE_TEMP_LIMIT"

# --- 10. Rueckbau laesst spaetere Aenderungen stehen ---------------------
feld rueck3 "$PI_CONFIG"
lauf temp_limit_setzen run
# Inhalt ZUERST in eine Variable: die Umleitung > leert die Datei, bevor
# eine Pipe daraus liest -- hier kam sonst eine leere Datei heraus und der
# Test meldete einen Fehler im Rueckbau, den es nicht gab.
_inh="$(inhalt)"
printf '%s\n%s\n' "$_inh" "dtoverlay=test" >"$R/boot/firmware/config.txt"
lauf temp_limit_rueckbau run
check "Rueckbau mit fremder Zeile: rc 0" "$RC" 0
check "Rueckbau: alte temp_limit-Zeile wieder da" "$(grep -m1 '^temp_limit=' "$R/boot/firmware/config.txt")" "temp_limit=65"
check "Rueckbau: spaetere Fremdzeile bleibt" "$(grep -m1 '^dtoverlay=test' "$R/boot/firmware/config.txt")" "dtoverlay=test"

# --- 11. Rueckbau ohne Eintrag raet nicht --------------------------------
feld rueck4 "$PI_CONFIG"
lauf temp_limit_rueckbau run
check "Rueckbau ohne Eintrag: rc 0" "$RC" 0
check "Rueckbau ohne Eintrag: Datei unberuehrt" "$(inhalt)" "$PI_CONFIG"
hat "Rueckbau ohne Eintrag: sagt es" "$AUS" "nichts zurueckzubauen"

# --- 12. Fehlereinspeisung: Schreiben verdreht ---------------------------
# Ohne Nachweis waere das ein stiller Erfolg: rc 0, "ersetzt" gemeldet,
# Datei kaputt.
feld fehler "$PI_CONFIG"
lauf temp_limit_setzen run schreibfehler
check "Schreibfehler: rc 1" "$RC" 1
hat "Schreibfehler: erkannt" "$AUS" "liest sich nach dem Schreiben anders"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
