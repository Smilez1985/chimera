#!/bin/sh
# Tests fuer lib/cmdline.sh -- PSI in der Kernel-Kommandozeile (Schritt 28).
#
# Geprueft wird die echte Bibliothek (Regel 9) in einer erfundenen Wurzel:
# die Kommandozeile liegt unter $R/boot/firmware/cmdline.txt, das Manifest
# unter $R/opt/chimera/state/manifest.tsv. Das echte /boot bleibt unberuehrt.
#
# Die Zeile im Spielfeld ist die **am Pi gemessene** (29.11.2026): Konsolen-
# und root-Parameter, `rootwait`, `fsck.repair` und `psi=1` standen dort von
# Hand -- hier ohne psi, denn genau das ist der Fall "frisches Geraet".
#
# CHIMERA_CMDLINE_LIB ueberstimmt die Bibliothek (counter-check-psi.sh).

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
export HERE
LIB="${CHIMERA_CMDLINE_LIB:-$HERE/lib/cmdline.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-psi.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 -- erwartet '$3', bekam '$2'"; fi; }
hat() { if printf '%s' "$2" | grep -qF -- "$3"; then ok "$1"; else bad "$1 -- '$3' fehlt in: $2"; fi; }
hatnicht() { if printf '%s' "$2" | grep -qF -- "$3"; then bad "$1 -- '$3' steht doch in: $2"; else ok "$1"; fi; }

printf '=== PSI in der Kommandozeile (lib/cmdline.sh) ===\n'

PI_ZEILE='console=serial0,115200 console=tty1 root=PARTUUID=1234-abcd rootfstype=ext4 fsck.repair=yes rootwait'

# --- Spielfeld ------------------------------------------------------------
# $1 Name, $2 Inhalt der Datei ("" = Datei fehlt), $3 Pfad (Vorgabe firmware)
feld() {
	F="$W/$1"; R="$F/root"
	mkdir -p "$R/opt/chimera/state"
	_p="${3:-/boot/firmware/cmdline.txt}"
	if [ -n "${2:-}" ]; then
		mkdir -p "$R$(dirname "$_p")"
		printf '%s\n' "$2" >"$R$_p"
		cp "$R$_p" "$F/original"
	fi
	: >"$F/spur"
}

# $1 Funktion, $2 Modus (run|dry), $3 Stub (leer|schreibfehler)
lauf() {
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		CHIMERA_MANIFEST="$R/opt/chimera/state/manifest.tsv"
		CHIMERA_LOG_DIR="$F"; CHIMERA_LOGFILE=""
		CHIMERA_MODE="${2:-run}"; CHIMERA_STEP=28-psi; export CHIMERA_STEP
		. "$HERE/lib/common.sh"
		. "$HERE/lib/manifest.sh"
		. "$LIB"
		# Fehler einspeisen: schreibt etwas anderes als verlangt. Nur so
		# laesst sich pruefen, dass der Nachweis nach dem Schreiben wirklich
		# hinsieht -- bei gelungenem Schreiben sieht er immer "richtig", auch
		# wenn er nichts misst.
		case "${3:-}" in
			schreibfehler)
				write_atomic() { printf 'kaputt\n' >"$1"; } ;;
		esac
		"$1" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
	RC="$(cat "$F/rc")"
	AUS="$(cat "$F/aus")"
}

inhalt() { cat "$R${1:-/boot/firmware/cmdline.txt}" 2>/dev/null; }
anzahl_sicherungen() { ls "$R/boot/firmware"/cmdline.txt.chimera-*.bak 2>/dev/null | wc -l | tr -d ' '; }

# --- 1. Der Normalfall ----------------------------------------------------
feld norm "$PI_ZEILE"
lauf cmdline_psi_einrichten run
check "rc 0" "$RC" 0
check "genau eine Zeile" "$(inhalt | wc -l | tr -d ' ')" 1
check "alter Inhalt bleibt vorne stehen" "$(inhalt)" "$PI_ZEILE psi=1"
hat "Meldung nennt den Zusatz" "$AUS" "psi=1' ergaenzt"
hat "Meldung sagt: ab dem naechsten Start" "$AUS" "naechsten Start"
check "eine Sicherung angelegt" "$(anzahl_sicherungen)" 1
check "Sicherung ist die alte Zeile" "$(cat "$R"/boot/firmware/cmdline.txt.chimera-*.bak)" "$PI_ZEILE"
if grep -q 'sicherung' "$R/opt/chimera/state/manifest.tsv" 2>/dev/null; then
	ok "Sicherung steht im Manifest"
else
	bad "Sicherung steht nicht im Manifest"
fi

# --- 2. Idempotent: zweiter Lauf ------------------------------------------
lauf cmdline_psi_einrichten run
check "zweiter Lauf: rc 0" "$RC" 0
hat "zweiter Lauf sagt: steht schon" "$AUS" "steht schon"
check "zweiter Lauf: Wort nur einmal" \
	"$(tr ' ' '\n' <"$R/boot/firmware/cmdline.txt" | grep -cx 'psi=1')" 1
check "zweiter Lauf: keine zweite Sicherung" "$(anzahl_sicherungen)" 1

# --- 3. Trockenlauf aendert nichts ---------------------------------------
feld trocken "$PI_ZEILE"
lauf cmdline_psi_einrichten dry
check "Trockenlauf: rc 0" "$RC" 0
check "Trockenlauf: Datei unveraendert" "$(inhalt)" "$PI_ZEILE"
check "Trockenlauf: keine Sicherung" "$(anzahl_sicherungen)" 0
hat "Trockenlauf sagt, was er taete" "$AUS" "[wuerde]"

# --- 4. Mehrzeilige Datei: nicht anfassen --------------------------------
feld zwei 'console=tty1
root=/dev/mmcblk0p2'
lauf cmdline_psi_einrichten run
check "mehrzeilig: rc 2" "$RC" 2
check "mehrzeilig: Datei unberuehrt" "$(inhalt)" "console=tty1
root=/dev/mmcblk0p2"
hat "mehrzeilig: Grund genannt" "$AUS" "nicht genau eine Zeile"
check "mehrzeilig: keine Sicherung (nichts angefasst)" "$(anzahl_sicherungen)" 0

# --- 5. Keine Kommandozeile: nichts tun, kein Fehler ----------------------
feld leer ''
lauf cmdline_psi_einrichten run
check "ohne Datei: rc 0" "$RC" 0
hat "ohne Datei: benannt" "$AUS" "Keine Kernel-Kommandozeile"

# --- 6. Aeltere Ablage /boot/cmdline.txt ---------------------------------
feld alt "$PI_ZEILE" /boot/cmdline.txt
lauf cmdline_psi_einrichten run
check "/boot/cmdline.txt: rc 0" "$RC" 0
check "/boot/cmdline.txt: gesetzt" "$(cat "$R/boot/cmdline.txt")" "$PI_ZEILE psi=1"

# --- 7. Wortweise, nicht als Teilstring ----------------------------------
feld nopsi "$PI_ZEILE nopsi=1"
lauf cmdline_psi_einrichten run
check "nopsi=1 gilt nicht als Treffer" "$RC" 0
check "nopsi=1: psi=1 wird ergaenzt" "$(inhalt)" "$PI_ZEILE nopsi=1 psi=1"

# --- 8. Rueckbau ----------------------------------------------------------
feld rueck "$PI_ZEILE"
lauf cmdline_psi_einrichten run
check "Rueckbau: erst setzen" "$RC" 0
lauf cmdline_psi_rueckbau run
check "Rueckbau: rc 0" "$RC" 0
check "Rueckbau: Zeile wie vorher" "$(inhalt)" "$PI_ZEILE"
hat "Rueckbau: Sicherung wird benannt" "$AUS" ".bak"

# Ohne Manifest-Eintrag wird nicht geraten.
feld rueck2 "$PI_ZEILE psi=1"
lauf cmdline_psi_rueckbau run
check "Rueckbau ohne Eintrag: rc 0" "$RC" 0
check "Rueckbau ohne Eintrag: Datei unberuehrt" "$(inhalt)" "$PI_ZEILE psi=1"
hat "Rueckbau ohne Eintrag: sagt es" "$AUS" "nichts zurueckzubauen"

# --- 9. Rueckbau laesst andere Aenderungen stehen ------------------------
feld rueck3 "$PI_ZEILE"
lauf cmdline_psi_einrichten run
printf '%s\n' "$PI_ZEILE psi=1 cgroup_enable=memory" >"$R/boot/firmware/cmdline.txt"
lauf cmdline_psi_rueckbau run
check "Rueckbau: rc 0 bei fremdem Zusatz" "$RC" 0
check "Rueckbau: fremder Zusatz bleibt" "$(inhalt)" "$PI_ZEILE cgroup_enable=memory"

# --- 10. Der Nachweis nach dem Schreiben greift wirklich ------------------
# Der Schreibvorgang wird verdreht (Fehler eingespeist). Ohne den Nachweis
# waere das ein stiller Erfolg: rc 0, "ergaenzt" gemeldet, Datei kaputt.
feld fehler "$PI_ZEILE"
lauf cmdline_psi_einrichten run schreibfehler
check "Schreibfehler: rc 1" "$RC" 1
hat "Schreibfehler: erkannt und benannt" "$AUS" "liest sich nach dem Schreiben anders"
hat "Schreibfehler: Sicherung als Rueckweg genannt" "$AUS" "Sicherung daneben ist der Rueckweg"
hatnicht "Schreibfehler: kein Erfolg gemeldet" "$AUS" "ergaenzt."

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
