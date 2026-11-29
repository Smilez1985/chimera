#!/bin/sh
# abgleich.sh -- Wurde der Stand, der im Repo liegt, auch WIRKLICH eingespielt?
#
# Anlass (4.11.2026): Die Aenderungen vom 3.11. lagen nur per `scp` in
# /opt/chimera/productive/code. `/opt/chimera/source` stand auf einem alten
# Commit. Beim naechsten Start kopierte der Hardware-Abgleich `source` ueber
# `productive` -- und rollte damit vier Commits zurueck, ohne dass es jemand
# merkte. Der Dienst lief, die Tests waren gruen, nur der Code war alt.
#
# Dieses Werkzeug vergleicht vier Dinge:
#   1. den Quellbaum (/opt/chimera/source) mit dem eingespielten Stand
#      (/opt/chimera/productive/code)
#   2. den festgehaltenen Stand im Zustand mit dem, was der Aufrufer
#      erwartet (--erwartet <commit>). Der Quellbaum hat kein .git.
#      Seit dem Rust-Umbau (29.11.2026) schreibt Schritt 55
#      state/rust-stand mit "<commit> <hash des rust/-Baums> <version>";
#      die aeltere Datei state/quelle-commit gibt es nur noch in alten
#      Installationen und wird weiter gelesen.
#   3. den Hash des rust/-Baums im Quellbaum gegen den im Zustand: nur
#      wenn beide gleich sind, gehoert das abgelegte Binary zum Inhalt.
#   4. optional: den Arbeitsbaum des Repos gegen den Quellbaum
#
# Randnotiz 29.11.2026: Bis hierher las Schritt 2 ausschliesslich
# state/quelle-commit. Nach dem Rust-Umbau existierte die Datei nicht
# mehr, gelesen wurde "" -- das Werkzeug meldete "Commit im Zustand: ?"
# und "Ergebnis: entspricht der Quelle", statt den fehlenden Stand als
# Befund zu nennen.
#
# Portabel seit 29.11.2026: verglichen wird ueber Pruefsummenlisten (find +
# sha256sum), nicht ueber `diff -r -x`. BusyBox-diff kennt -x nicht und
# brach mit "unrecognized option" ab -- der Abgleich haette auf jedem
# Geraet ohne GNU-diff nur Fehlermeldungen als "Abweichung" gemeldet.
#
# Aufruf (auf dem Geraet, als root lesbar oder mit sudo):
#   sh abgleich.sh                          Quellbaum gegen produktiv
#   sh abgleich.sh --erwartet $(git rev-parse --short HEAD)
#   sh abgleich.sh --repo /pfad/zum/klon    Klon gegen Quellbaum
#   sh abgleich.sh --zustand <datei> --alt-zustand <datei>
#                                           andere Zustandsablagen (Test)
#
# Exitcode: 0 gleich, 1 Unterschied (mit Fundstelle), 2 Aufruffehler.

set -u

QUELLE=/opt/chimera/source
ZIEL=/opt/chimera/productive/code
STATE=/opt/chimera/state/quelle-commit
RUST_STAND=/opt/chimera/state/rust-stand
ERWARTET=""
REPO=""

while [ $# -gt 0 ]; do
	case "$1" in
	--erwartet)    ERWARTET="${2:-}"; shift 2 ;;
	--repo)        REPO="${2:-}"; shift 2 ;;
	--quelle)      QUELLE="${2:-}"; shift 2 ;;
	--ziel)        ZIEL="${2:-}"; shift 2 ;;
	--zustand)     RUST_STAND="${2:-}"; shift 2 ;;
	--alt-zustand) STATE="${2:-}"; shift 2 ;;
	-h|--help)     sed -n '2,40p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
	*) echo "unbekannte Option: $1" >&2; exit 2 ;;
	esac
done

lesen() { [ -r "$1" ] && cat "$1" || { sudo -n cat "$1" 2>/dev/null; }; }

FEHLER=0
sag()    { printf '%s\n' "$*"; }
befund() { printf 'ABWEICHUNG: %s\n' "$*"; FEHLER=1; }
hinweis() { printf 'HINWEIS: %s\n' "$*"; }

# --- Pruefsummen ----------------------------------------------------------
# Was nicht zum Stand gehoert: Versionsverwaltung, Bytecode, Testreste.
# Dieselbe Auswahl wie installer/lib/source.sh (_SRC_AUSSCHLUSS) -- sonst
# meldet der Abgleich Abweichungen, die der Installer bewusst nicht kopiert.
_summe() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }

# Liste "<sha256>\t./<pfad>" eines Baums, nach Pfad sortiert.
# Tabulator als Trenner, nicht Leerzeichen: Dateinamen mit Leerzeichen sind
# hier keine Theorie (docs/ hat welche) und wuerden sonst zerlegt.
# Leere Ausgabe = Baum fehlt oder ist nicht vollstaendig lesbar.
baum_liste() { # $1 Baum
	[ -d "$1" ] || return 1
	( cd "$1" || exit 1
	  _bl_f="$(find . \( -name .git -o -name __pycache__ -o -name .pytest_cache \
			-o -name .testtmp -o -name logs -o -path ./rust/target \) -prune -o \
		-type f ! -name '*.pyc' -print | LC_ALL=C sort)" || exit 1
	  [ -z "$_bl_f" ] || printf '%s\n' "$_bl_f" | while IFS= read -r _bl_p; do
		[ -n "$_bl_p" ] || continue
		_bl_s="$(_summe "$_bl_p")" || exit 1
		# Datei waehrend des Laufs verschwunden: nicht raten, abbrechen.
		[ -n "$_bl_s" ] || exit 1
		printf '%s\t%s\n' "$_bl_s" "$_bl_p"
	  done )
}

# Hash ueber einen Baum -- dieselbe Rechnung wie rust_baum_hash in
# installer/steps/55-rust.sh (ohne target/, Pfade sortiert unter LC_ALL=C,
# je Datei "<sha256>  <pfad>", darueber die Summe). Weicht die Rechnung ab,
# meldet der Abgleich falsch; darum keine eigene Variante.
baum_hash() { # $1 Baum
	[ -d "$1" ] || return 1
	( cd "$1" || exit 1
	  _bh_l="$(find . -path ./target -prune -o -type f -print | LC_ALL=C sort |
		while IFS= read -r _bh_f; do
			_bh_s="$(_summe "$_bh_f")" || exit 1
			[ -n "$_bh_s" ] || exit 1
			printf '%s  %s\n' "$_bh_s" "$_bh_f"
		done)" || exit 1
	  [ -n "$_bh_l" ] || exit 1
	  printf '%s\n' "$_bh_l" | sha256sum | cut -d' ' -f1 )
}

# Zwei Baeume vergleichen und jeden Unterschied einzeln benennen.
#
# Kein `diff`: BusyBox ohne FEATURE_DIFF_LONG_OPTIONS kennt `-x` nicht (der
# Abgleich brach dort mit "unrecognized option: x" ab), und das Ausgabeformat
# haengt vom Werkzeug ab (normal vs. unified) -- ein Parser darauf waere eine
# Falle. awk vergleicht die beiden Listen selbst.
vergleich() { # $1 A, $2 B, $3 Bezeichnung
	_v_a="$(mktemp "${TMPDIR:-/tmp}/abgleich-a.XXXXXX" 2>/dev/null)" || _v_a=""
	_v_b="$(mktemp "${TMPDIR:-/tmp}/abgleich-b.XXXXXX" 2>/dev/null)" || _v_b=""
	if [ -z "$_v_a" ] || [ -z "$_v_b" ]; then
		[ -n "$_v_a" ] && rm -f "$_v_a"
		echo "FEHLER: keine Zwischendatei anlegbar" >&2; exit 2
	fi
	if ! baum_liste "$1" >"$_v_a"; then
		befund "$3: $1 nicht vollstaendig lesbar"
		rm -f "$_v_a" "$_v_b"; return 0
	fi
	if ! baum_liste "$2" >"$_v_b"; then
		befund "$3: $2 nicht vollstaendig lesbar"
		rm -f "$_v_a" "$_v_b"; return 0
	fi
	_v_na="$(wc -l <"$_v_a")"
	_v_d="$(awk -F '\t' '
		FNR == NR { h[$2] = $1; next }
		{ if ($2 in h) { if (h[$2] != $1) print "anders\t" $2; delete h[$2] }
		  else print "nurb\t" $2 }
		END { for (p in h) print "nura\t" p }
	' "$_v_a" "$_v_b" | LC_ALL=C sort -k 2)"
	rm -f "$_v_a" "$_v_b"
	if [ -z "$_v_d" ]; then
		sag "$3: gleich ($_v_na Dateien)"
	else
		while IFS="$(printf '\t')" read -r _v_art _v_p; do
			case "$_v_art" in
			anders) befund "$3: Inhalt anders: $_v_p" ;;
			nura)   befund "$3: nur in $1: $_v_p" ;;
			nurb)   befund "$3: nur in $2: $_v_p" ;;
			esac
		done <<EOF
$_v_d
EOF
	fi
	return 0
}

[ -d "$QUELLE" ] || { echo "FEHLER: Quellbaum $QUELLE fehlt" >&2; exit 2; }
[ -d "$ZIEL" ]   || { echo "FEHLER: eingespielter Stand $ZIEL fehlt" >&2; exit 2; }

# --- 1. Quellbaum gegen eingespielten Stand --------------------------------
vergleich "$QUELLE" "$ZIEL" "Quelle/Produktiv"

# --- 2. Stand im Zustand --------------------------------------------------
# Zwei Ablagen, eine Wahrheit: rust-stand (seit dem Rust-Umbau) hat Vorrang,
# quelle-commit bleibt fuer Installationen, die noch davor stammen.
RUST_BAUM="$QUELLE/rust"
Z_COMMIT=""; Z_HASH=""; Z_VERSION=""; Z_DATEI=""
ZEILE="$(lesen "$RUST_STAND" 2>/dev/null | head -1)"
if [ -n "$ZEILE" ]; then
	Z_DATEI="$RUST_STAND"
	Z_COMMIT="$(printf '%s\n' "$ZEILE" | cut -d' ' -f1)"
	Z_HASH="$(printf '%s\n' "$ZEILE" | cut -d' ' -f2)"
	Z_VERSION="$(printf '%s\n' "$ZEILE" | cut -d' ' -f3)"
else
	Z_DATEI="$STATE"
	Z_COMMIT="$(lesen "$STATE" 2>/dev/null | tr -d '[:space:]')"
fi

if [ -n "$Z_COMMIT" ]; then
	sag "Commit im Zustand ($(basename "$Z_DATEI")): $Z_COMMIT${Z_VERSION:+ (Stand $Z_VERSION)}"
elif [ -d "$RUST_BAUM" ]; then
	# Ein Baum MIT rust/ ohne Stand ist ein Befund: er behauptet, einen
	# Rust-Teil zu haben, und niemand weiss, zu welchem Commit.
	befund "Kein Stand im Zustand (weder $RUST_STAND noch $STATE lesbar)"
else
	hinweis "Kein Stand im Zustand -- ohne rust/-Baum nicht vergleichbar."
fi

if [ -n "$ERWARTET" ]; then
	if [ "$Z_COMMIT" = "$ERWARTET" ]; then
		sag "Commit im Zustand: $Z_COMMIT (wie erwartet)"
	else
		befund "Commit im Zustand ist '${Z_COMMIT:-?}', erwartet '$ERWARTET'"
	fi
else
	sag "Commit im Zustand: ${Z_COMMIT:-?} (kein --erwartet angegeben, nicht verglichen)"
fi

# --- 3. Gehoert das Binary zum Inhalt des Quellbaums? ---------------------
# Der Zustand nennt den Hash des rust/-Baums, aus dem das abgelegte Binary
# gebaut wurde. Weicht der Quellbaum davon ab, laeuft ein Binary zu einem
# anderen Inhalt -- genau der Fall, der am 3.11. vier Commits zurueckrollte.
if [ -z "$Z_HASH" ]; then
	sag "Zustand nennt keinen rust/-Baum -- Binaries nicht gegen den Inhalt geprueft."
elif [ ! -d "$RUST_BAUM" ]; then
	sag "Kein rust/-Baum unter $RUST_BAUM -- nicht verglichen."
else
	IST_HASH="$(baum_hash "$RUST_BAUM")"
	if [ -z "$IST_HASH" ]; then
		befund "rust/-Baum unter $RUST_BAUM liess sich nicht hashen (unvollstaendig lesbar?)"
	elif [ "$IST_HASH" = "$Z_HASH" ]; then
		sag "rust/-Baum: $IST_HASH (wie im Zustand -- Binary passt zum Inhalt)"
	else
		befund "rust/-Baum ist $IST_HASH, im Zustand steht $Z_HASH"
	fi
fi

# --- 4. optional: Arbeitsbaum des Repos gegen den Quellbaum ---------------
if [ -n "$REPO" ]; then
	[ -d "$REPO" ] || { echo "FEHLER: Repo $REPO fehlt" >&2; exit 2; }
	vergleich "$REPO" "$QUELLE" "Repo/Quelle"
fi

if [ "$FEHLER" -eq 0 ]; then
	sag "Ergebnis: der eingespielte Stand entspricht der Quelle."
fi
exit "$FEHLER"
