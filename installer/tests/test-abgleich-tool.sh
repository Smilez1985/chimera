#!/bin/sh
# Tests fuer tools/abgleich.sh -- "liegt der Stand, der im Repo ist, auch
# wirklich auf dem Geraet, und gehoert das Binary zu diesem Inhalt?"
#
# Anlass (29.11.2026): Nach dem Rust-Umbau existiert state/quelle-commit
# nicht mehr (Schritt 55 schreibt state/rust-stand, Schritt 00 raeumt die
# alte Datei weg). Das Werkzeug las die verschwundene Datei, bekam "" und
# meldete "Commit im Zustand: ?" -- ein stiller Erfolg an der Stelle, an der
# es um genau die Frage "welcher Stand laeuft da?" geht.
#
# Geprueft wird das echte Skript gegen erfundene Baeume; die Zustandsablagen
# werden mit --zustand/--alt-zustand umgebogen, damit der Test nichts
# ausserhalb seines Verzeichnisses anfasst.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
# CHIMERA_ABGLEICH_TOOL ueberstimmt das Werkzeug (Gegenprobe).
TOOL="${CHIMERA_ABGLEICH_TOOL:-$HERE/../tools/abgleich.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo "kein brauchbares Testverzeichnis"; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-abgleich.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap '[ -n "${KEEP:-}" ] || rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() {
	if [ "$2" = "$3" ]; then ok "$1"
	else bad "$1 -- erwartet '$3', bekam '$2'"; fi
}

[ -f "$TOOL" ] || { printf 'Werkzeug fehlt: %s\n' "$TOOL"; exit 2; }

printf '=== Abgleich (tools/abgleich.sh) ===\n'

# --- Pruefbaum -------------------------------------------------------------
# gleiche Rechnung wie das Werkzeug: je Datei "<sha>  <pfad>", sortiert,
# darueber die Summe.
baum_hash() {
	( cd "$1" || exit 1
	  find . -path ./target -prune -o -type f -print | LC_ALL=C sort |
		while IFS= read -r f; do
			printf '%s  %s\n' "$(sha256sum "$f" | cut -d' ' -f1)" "$f"
		done | sha256sum | cut -d' ' -f1 )
}

baum() { # $1 Pfad -- Quellbaum mit rust/-Teil
	mkdir -p "$1/rust/crates" "$1/src"
	printf '0.1.0-pre\n' >"$1/VERSION"
	printf 'fn main() {}\n' >"$1/rust/crates/main.rs"
	printf 'print(1)\n' >"$1/src/chimera.py"
}

brauchbar() { # $1 rust-Baum -- Inhalt aendern, ohne target/ zu beruehren
	printf 'fn andere() {}\n' >"$1/crates/main.rs"
}

Q="$W/source"; Z="$W/productive"
baum "$Q"; baum "$Z"
H_Q="$(baum_hash "$Q/rust")"
H_Z="$(baum_hash "$Z/rust")"

sag() {   # $1 Name, $2 Datei, $3 Inhalt
	printf '%s\n' "$3" >"$2"
}

lauf() {  # Ausgabe nach $W/aus, rc nach $W/rc
	set +e
	sh "$TOOL" --quelle "$Q" --ziel "$Z" \
		--zustand "$W/rust-stand" --alt-zustand "$W/quelle-commit" "$@" \
		>"$W/aus" 2>&1
	echo $? >"$W/rc"
	set -e
}
hat() { grep -q -- "$1" "$W/aus" && ok "$2" || bad "$2 (Ausgabe: $(tr '\n' '|' <"$W/aus"))"; }
hatnicht() { grep -q -- "$1" "$W/aus" && bad "$2" || ok "$2"; }

# --- 1. Baeume gleich/verschieden -----------------------------------------
# Ein Stand wird gesetzt, sonst meldet das Werkzeug (zu Recht) "kein Stand
# im Zustand" -- das ist ein eigener Fall, siehe Abschnitt 4.
: >"$W/quelle-commit"
printf '80f000b %s 0.1.0-pre\n' "$H_Z" >"$W/rust-stand"
lauf
check "gleiche Baeume: rc 0" "$(cat "$W/rc")" 0
hat "Quelle/Produktiv: gleich (3 Dateien)" "gleiche Baeume: gemeldet"

printf 'x\n' >"$Z/src/zusatz.py"
lauf
check "zusaetzliche Datei: rc 1" "$(cat "$W/rc")" 1
hat "ABWEICHUNG: Quelle/Produktiv: nur in" "zusaetzliche Datei: benannt"
hat "./src/zusatz.py" "zusaetzliche Datei: mit Pfad"

# Geaenderter Inhalt bei gleichem Pfad ist etwas anderes als "nur da".
printf 'print(2)\n' >"$Z/src/chimera.py"
rm -f "$Z/src/zusatz.py"
lauf
check "geaenderter Inhalt: rc 1" "$(cat "$W/rc")" 1
hat "Quelle/Produktiv: Inhalt anders: ./src/chimera.py" "geaenderter Inhalt: benannt"
printf 'print(1)\n' >"$Z/src/chimera.py"
lauf
check "nach Ruecknahme: rc 0" "$(cat "$W/rc")" 0

# --- 2. Stand kommt aus rust-stand (nicht mehr aus quelle-commit) ---------
lauf --erwartet 80f000b
check "rust-stand, Commit passt: rc 0" "$(cat "$W/rc")" 0
hat "Commit im Zustand (rust-stand): 80f000b" "rust-stand: Commit gelesen"

lauf --erwartet 1234567
check "rust-stand, falscher Commit: rc 1" "$(cat "$W/rc")" 1
hat "erwartet '1234567'" "rust-stand: falscher Commit benannt"

# Die alte Ablage bleibt lesbar (Installationen von vor dem Rust-Umbau).
: >"$W/rust-stand"
sag stand "$W/quelle-commit" "aaa1111"
lauf --erwartet aaa1111
check "quelle-commit, Commit passt: rc 0" "$(cat "$W/rc")" 0
hat "Commit im Zustand (quelle-commit): aaa1111" "quelle-commit: gelesen"

# --- 3. Gehoert das Binary zum Inhalt? ------------------------------------
: >"$W/quelle-commit"
sag stand "$W/rust-stand" "80f000b $H_Z 0.1.0-pre"
lauf
hat "rust/-Baum: $H_Z (wie im Zustand" "rust-Baum gleich: gemeldet"

# Ohne Gegenprobe waere das nur eine Behauptung: der Baum sei jetzt ein
# anderer. Gemessen wird der Inhalt, nicht die Zeit -- darum target/ leer
# anlegen, das zaehlt nicht mit.
brauchbar "$Q/rust"
H_NEU="$(baum_hash "$Q/rust")"
if [ "$H_NEU" = "$H_Z" ]; then bad "Mutation griff nicht (Hash unveraendert)"; fi
lauf
check "anderer rust/-Baum: rc 1" "$(cat "$W/rc")" 1
hat "ABWEICHUNG: rust/-Baum ist $H_NEU" "anderer rust/-Baum: benannt"

mkdir -p "$Q/rust/target"
printf 'muell\n' >"$Q/rust/target/bau.o"
check "target/ zaehlt beim Hash nicht mit" "$(baum_hash "$Q/rust")" "$H_NEU"
# main.rs zurueck, target/ liegt noch da: das ist Bauabfall, kein Stand.
printf 'fn main() {}\n' >"$Q/rust/crates/main.rs"
lauf
check "zurueckgesetzt, target/ bleibt unzaehlig: rc 0" "$(cat "$W/rc")" 0
hatnicht "target" "target/ erscheint nicht als Abweichung"

# --- 4. Kein Stand, aber ein rust/-Baum: Befund, kein Schweigen -----------
: >"$W/rust-stand"; : >"$W/quelle-commit"
lauf
check "ohne Zustand + rust/: rc 1" "$(cat "$W/rc")" 1
hat "ABWEICHUNG: Kein Stand im Zustand" "ohne Zustand + rust/: benannt"

# Ohne rust/-Baum ist die Frage nicht zu stellen -- dann nur ein Hinweis.
rm -rf "$Q/rust" "$Z/rust"
: >"$W/rust-stand"
lauf
check "ohne rust/-Baum: rc 0" "$(cat "$W/rc")" 0
hat "HINWEIS: Kein Stand im Zustand" "ohne rust/-Baum: Hinweis statt Befund"

# --- 5. Aufruffehler -------------------------------------------------------
set +e
sh "$TOOL" --quelle "$W/gibt-es-nicht" --ziel "$Z" >"$W/aus" 2>&1; _rc=$?
set -e
check "fehlender Quellbaum: rc 2" "$_rc" 2
set +e
sh "$TOOL" --gibtsnicht >"$W/aus" 2>&1; _rc=$?
set -e
check "unbekannte Option: rc 2" "$_rc" 2

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
