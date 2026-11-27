#!/bin/sh
# Tests fuer lib/tmp.sh -- der /tmp-Deckel (Schritt 26).
#
# Geprueft wird die echte Bibliothek (Regel 9) in einer erfundenen Wurzel:
# fstab und /proc/mounts liegen unter $R, `mount` ist eine Shell-Funktion, die
# tut, was ein echtes `mount -o remount,size=...` tut -- naemlich die Grenze in
# /proc/mounts eintragen. Damit ist der Nachweis pruefbar, ohne /tmp des
# Rechners anzufassen.
#
# Die fstab-Zeile im Spielfeld ist die **am Pi gemessene** (27.11.2026):
#   tmpfs /tmp tmpfs size=8423M,noatime,lazytime,nodev,nosuid,mode=1777
#
# CHIMERA_TMP_LIB ueberstimmt die Bibliothek (counter-check-tmp.sh).

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
export HERE
LIB="${CHIMERA_TMP_LIB:-$HERE/lib/tmp.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-tmp.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 -- erwartet '$3', bekam '$2'"; fi; }
hat() { if printf '%s' "$2" | grep -qF -- "$3"; then ok "$1"; else bad "$1 -- '$3' fehlt in: $2"; fi; }

printf '=== /tmp-Deckel (lib/tmp.sh) ===\n'

# --- Spielfeld ------------------------------------------------------------
# $1 Name, $2 = "tmpfs" | "scheibe" | "ohne"
feld() {
	F="$W/$1"; R="$F/root"
	mkdir -p "$R/etc" "$R/proc" "$R/opt/chimera/state"
	case "$2" in
		tmpfs)
			printf 'tmpfs /tmp tmpfs size=8423M,noatime,lazytime,nodev,nosuid,mode=1777\n' >"$R/etc/fstab"
			printf 'tmpfs /tmp tmpfs rw,nosuid,nodev,noatime,lazytime,size=8625152k 0 0\n' >"$R/proc/mounts" ;;
		scheibe)
			printf '/dev/mmcblk0p2 /tmp ext4 defaults,noatime 0 2\n' >"$R/etc/fstab"
			printf '/dev/mmcblk0p2 /tmp ext4 rw,noatime 0 0\n' >"$R/proc/mounts" ;;
		ohne)
			printf 'tmpfs /var/log tmpfs size=50M,nodev,nosuid 0 0\n' >"$R/etc/fstab"
			printf 'tmpfs /var/log tmpfs rw,nodev,nosuid,size=51200k 0 0\n' >"$R/proc/mounts" ;;
	esac
	cp "$R/etc/fstab" "$F/fstab-original"
	: >"$F/spur"
}

# $1 Funktion, $2 Modus, $3 Verhalten von mount (ok|still|fehler)
lauf() {
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		TEST_R="$R"; TEST_F="$F"; export TEST_R TEST_F
		CHIMERA_MANIFEST="$R/opt/chimera/state/manifest.tsv"
		CHIMERA_LOG_DIR="$F"; CHIMERA_LOGFILE=""
		CHIMERA_MODE="${2:-run}"; CHIMERA_STEP=26-tmp
		. "$HERE/lib/common.sh"
		. "$HERE/lib/manifest.sh"
		. "$LIB"

		# $1 = -o, $2 = remount,size=..., $3 = /tmp -- das Verhalten kommt
		# deshalb aus einer Variable, nicht aus einem Argument.
		MV="${3:-ok}"
		mount() {
			printf 'mount %s\n' "$*" >>"$F/spur"
			case "$MV" in
				fehler)
					printf 'mount: /tmp: Neu-Einhaengen gescheitert.\n' >&2
					return 32 ;;
				still)
					# "erfolgreich", aber ohne Wirkung -- genau der Fall,
					# den der Nachweis in /proc/mounts fangen muss.
					return 0 ;;
			esac
			# remount,size=128M -> Grenze in /proc/mounts eintragen
			_gr="${2##*,size=}"
			case "$_gr" in
				*k|*K) _gr="${_gr%?}"; _mb=$((_gr)) ;;
				*[mM]) _gr="${_gr%?}"; _mb=$((_gr * 1024)) ;;
				*[gG]) _gr="${_gr%?}"; _mb=$((_gr * 1024 * 1024)) ;;
				'') return 0 ;;
				*) _mb=$((_gr / 1024)) ;;
			esac
			awk -v mb="$_mb" '$2 == "/tmp" { sub(/size=[^,]*/, "size=" mb "k", $4) } { print }' \
				"$R/proc/mounts" >"$F/m" && mv "$F/m" "$R/proc/mounts"
			return 0
		}
		"$1" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
	RC="$(cat "$F/rc")"
	AUS="$(cat "$F/aus")"
}

# --- 1. Der Normalfall: aus 8,2 GiB werden 128 MiB ------------------------
feld norm tmpfs
lauf tmp_deckel_einrichten run ok
check "tmpfs: rc 0" "$RC" 0
check "tmpfs: eine Zeile fuer /tmp, jetzt mit size=128M" \
	"$(grep -c '^tmpfs /tmp tmpfs .*size=128M' "$R/etc/fstab")" 1
check "tmpfs: die alte Groesse ist weg" \
	"$(grep -c 'size=8423M' "$R/etc/fstab" || true)" 0
for _o in noatime lazytime nodev nosuid mode=1777; do
	check "tmpfs: Option $_o bleibt" \
		"$(grep -c "^tmpfs /tmp tmpfs .*$_o" "$R/etc/fstab")" 1
done
check "tmpfs: /proc/mounts meldet 128 MiB" \
	"$(awk '$2 == "/tmp" { print $4 }' "$R/proc/mounts")" \
	"rw,nosuid,nodev,noatime,lazytime,size=131072k"
check "tmpfs: remount wurde gerufen" "$(grep -c 'remount,size=128M' "$F/spur")" 1
hat "tmpfs: der Nachweis wird genannt" "$AUS" "134217728 Bytes"
check "tmpfs: alte Zeile steht im Manifest" \
	"$(awk -F'\t' '$3 == "fstab" { print $5 }' "$R/opt/chimera/state/manifest.tsv")" \
	"tmpfs /tmp tmpfs size=8423M,noatime,lazytime,nodev,nosuid,mode=1777"

# --- 2. Zweiter Lauf: nichts tun, nichts neu merken -----------------------
cp "$R/etc/fstab" "$F/fstab-nach-1"
: >"$F/spur"
lauf tmp_deckel_einrichten run ok
check "zweiter Lauf: rc 0" "$RC" 0
check "zweiter Lauf: fstab byte-gleich" \
	"$(cmp -s "$F/fstab-nach-1" "$R/etc/fstab" && echo gleich)" "gleich"
check "zweiter Lauf: kein remount" "$(grep -c 'mount ' "$F/spur" || true)" 0
hat "zweiter Lauf: sagt, dass es schon steht" "$AUS" "schon"

# --- 3. Trockenlauf aendert nichts ---------------------------------------
feld trocken tmpfs
lauf tmp_deckel_einrichten dry ok
check "trocken: rc 0" "$RC" 0
check "trocken: fstab unveraendert" \
	"$(cmp -s "$F/fstab-original" "$R/etc/fstab" && echo gleich)" "gleich"
check "trocken: kein remount" "$(grep -c 'mount ' "$F/spur" || true)" 0
check "trocken: kein Manifest-Eintrag" \
	"$([ -f "$R/opt/chimera/state/manifest.tsv" ] && echo da || echo weg)" "weg"
hat "trocken: sagt, was es taete" "$AUS" "wuerde"

# --- 4. /tmp ist keine tmpfs: nicht anfassen -----------------------------
feld scheibe scheibe
lauf tmp_deckel_einrichten run ok
check "Scheibe: rc 0" "$RC" 0
check "Scheibe: fstab unveraendert" \
	"$(cmp -s "$F/fstab-original" "$R/etc/fstab" && echo gleich)" "gleich"
check "Scheibe: kein remount" "$(grep -c 'mount ' "$F/spur" || true)" 0
hat "Scheibe: der Grund wird gesagt" "$AUS" "keine tmpfs"

feld ohne ohne
lauf tmp_deckel_einrichten run ok
check "ohne /tmp-Zeile: rc 0" "$RC" 0
check "ohne /tmp-Zeile: fstab unveraendert" \
	"$(cmp -s "$F/fstab-original" "$R/etc/fstab" && echo gleich)" "gleich"

# --- 5. remount scheitert: Befund, aber die fstab ist geschrieben ---------
feld kaputt tmpfs
lauf tmp_deckel_einrichten run fehler
check "remount scheitert: rc 1" "$RC" 1
hat "remount scheitert: wird benannt" "$AUS" "gescheitert"
check "remount scheitert: fstab ist trotzdem geschrieben" \
	"$(grep -c 'size=128M' "$R/etc/fstab")" 1
hat "remount scheitert: sagt, dass es beim Start gilt" "$AUS" "naechsten Start"

# --- 6. mount sagt 'ok', wirkt aber nicht: der Nachweis muss es fangen ---
feld still tmpfs
lauf tmp_deckel_einrichten run still
check "ohne Wirkung: rc 1" "$RC" 1
hat "ohne Wirkung: 'nicht wirksam' wird gesagt" "$AUS" "nicht wirksam"
check "ohne Wirkung: /proc/mounts unveraendert" \
	"$(grep -c 'size=8625152k' "$R/proc/mounts")" 1

# --- 7. Rueckbau ---------------------------------------------------------
feld rueck tmpfs
lauf tmp_deckel_einrichten run ok
check "Rueckbau: Deckel steht vorher" "$(grep -c 'size=128M' "$R/etc/fstab")" 1
lauf tmp_deckel_rueckbau run ok
check "Rueckbau: rc 0" "$RC" 0
check "Rueckbau: alte Zeile ist zurueck" \
	"$(cmp -s "$F/fstab-original" "$R/etc/fstab" && echo gleich)" "gleich"
check "Rueckbau: /proc/mounts wieder auf altem Wert" \
	"$(awk '$2 == "/tmp" { print $4 }' "$R/proc/mounts")" \
	"rw,nosuid,nodev,noatime,lazytime,size=8625152k"

feld leer tmpfs
lauf tmp_deckel_rueckbau run ok
check "Rueckbau ohne Deckel: rc 0" "$RC" 0
check "Rueckbau ohne Deckel: fstab unveraendert" \
	"$(cmp -s "$F/fstab-original" "$R/etc/fstab" && echo gleich)" "gleich"

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
