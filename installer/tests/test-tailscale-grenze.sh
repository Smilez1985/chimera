#!/bin/sh
# Tests fuer lib/tailscale_grenze.sh -- die Speichergrenze von tailscaled
# (Schritt 31).
#
# Geprueft wird die echte Bibliothek (Regel 9) in einer erfundenen Wurzel:
# Einheit und Drop-in liegen unter $R, `systemctl` ist eine Attrappe, die
# ihren Aufruf in eine Spurendatei schreibt und den Zustand nachbildet.
# Das echte /etc bleibt unberuehrt.
#
# CHIMERA_TAILSCALE_LIB ueberstimmt die Bibliothek (counter-check-tailscale.sh).

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
export HERE
LIB="${CHIMERA_TAILSCALE_LIB:-$HERE/lib/tailscale_grenze.sh}"
PASS=0; FAIL=0

: "${CHIMERA_TESTDIR:=${TMPDIR:-/tmp}}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo 'kein brauchbares Testverzeichnis'; exit 1; }
W="$(mktemp -d "$CHIMERA_TESTDIR/chimera-tailscale.XXXXXX" 2>/dev/null)" || W=""
if [ -z "$W" ] || [ ! -d "$W" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$W"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 -- erwartet '$3', bekam '$2'"; fi; }
hat() { if printf '%s' "$2" | grep -qF -- "$3"; then ok "$1"; else bad "$1 -- '$3' fehlt in: $2"; fi; }

printf '=== Speichergrenze tailscaled (lib/tailscale_grenze.sh) ===\n'

# --- Spielfeld ------------------------------------------------------------
# $1 Name, $2 = "da" | "fehlt"
feld() {
	F="$W/$1"; R="$F/root"
	mkdir -p "$R/opt/chimera/state" "$F"
	if [ "${2:-da}" = da ]; then
		mkdir -p "$R/usr/lib/systemd/system"
		printf '[Service]\nExecStart=/usr/sbin/tailscaled\n' \
			>"$R/usr/lib/systemd/system/tailscaled.service"
	fi
	: >"$F/spur"
}

# $1 Funktion, $2 Modus (run|dry), $3 Attrappen-Verhalten (ok|restart-fehlt|ohne-env)
lauf() {
	(
		set +e
		CHIMERA_ROOT="$R"; export CHIMERA_ROOT
		CHIMERA_MANIFEST="$R/opt/chimera/state/manifest.tsv"
		CHIMERA_LOG_DIR="$F"; CHIMERA_LOGFILE=""
		CHIMERA_MODE="${2:-run}"; CHIMERA_STEP=31-tailscale; export CHIMERA_STEP
		. "$HERE/lib/common.sh"
		. "$HERE/lib/manifest.sh"
		. "$LIB"
		# Das Verhalten der Attrappe kommt aus einer Variablen, nicht aus einem
		# Argument: `systemctl restart x` hat nur zwei, und $3 waere die Unit.
		MV="${3:-ok}"
		# Attrappe: schreibt jede Anfrage in die Spur und bildet den Zustand
		# nach. `show -p Environment` liefert die Variablen nur, wenn der
		# Drop-in wirklich im Drop-in-Verzeichnis des Spielfelds liegt --
		# damit faengt der Test ein "geschrieben, aber nicht dort".
		systemctl() {
			printf 'systemctl %s\n' "$*" >>"$F/spur"
			case "$1" in
			daemon-reload) return 0 ;;
			restart)
				[ "$MV" = restart-fehlt ] && return 1
				return 0 ;;
			is-active) [ "$MV" = restart-fehlt ] && return 1; return 0 ;;
			show)
				_d="$R/etc/systemd/system/tailscaled.service.d/gomemlimit.conf"
				if [ "$MV" = ohne-env ] || [ ! -f "$_d" ]; then
					echo "Environment="
				else
					echo "Environment=GOMEMLIMIT=40MiB GOGC=40"
				fi
				return 0 ;;
			esac
			return 0
		}
		"$1" >"$F/aus" 2>&1
		echo $? >"$F/rc"
	)
	RC="$(cat "$F/rc")"
	AUS="$(cat "$F/aus")"
}

dropin() { cat "$R/etc/systemd/system/tailscaled.service.d/gomemlimit.conf" 2>/dev/null; }
spur() { cat "$F/spur" 2>/dev/null; }

# --- 1. Ohne tailscaled passiert nichts ----------------------------------
feld ohne fehlt
lauf ts_grenze_setzen run
check "ohne Einheit: rc 0" "$RC" 0
hat "ohne Einheit: benannt" "$AUS" "Kein tailscaled.service"
check "ohne Einheit: nichts geschrieben" "$(dropin)" ""
check "ohne Einheit: kein systemctl" "$(spur)" ""

# --- 2. Der Normalfall ----------------------------------------------------
feld da da
lauf ts_grenze_setzen run
check "Normalfall: rc 0" "$RC" 0
hat "Normalfall: Drop-in nennt die Grenze" "$(dropin)" "GOMEMLIMIT=40MiB"
hat "Normalfall: Drop-in nennt GOGC" "$(dropin)" "GOGC=40"
hat "Normalfall: daemon-reload lief" "$(spur)" "systemctl daemon-reload"
hat "Normalfall: Dienst neu gestartet" "$(spur)" "systemctl restart tailscaled.service"
hat "Normalfall: nachgesehen" "$AUS" "laeuft mit GOMEMLIMIT=40MiB"

# --- 3. Idempotent: zweiter Lauf schreibt und startet nicht neu ----------
: >"$F/spur"
lauf ts_grenze_setzen run
check "zweiter Lauf: rc 0" "$RC" 0
hat "zweiter Lauf: sagt 'steht schon'" "$AUS" "steht schon"
check "zweiter Lauf: kein systemctl-Aufruf" "$(spur)" ""

# --- 4. Trockenlauf aendert nichts ---------------------------------------
feld trocken da
lauf ts_grenze_setzen dry
check "Trockenlauf: rc 0" "$RC" 0
check "Trockenlauf: nichts geschrieben" "$(dropin)" ""
check "Trockenlauf: kein systemctl" "$(spur)" ""
hat "Trockenlauf sagt, was er taete" "$AUS" "[wuerde]"

# --- 5. Geschrieben, aber der Dienst traegt die Grenze nicht ------------
feld kaputt da
lauf ts_grenze_setzen run ohne-env
check "ohne Umgebung im Dienst: rc 1" "$RC" 1
hat "ohne Umgebung im Dienst: benannt" "$AUS" "traegt die Grenze nicht"

# --- 6. Neustart scheitert ----------------------------------------------
feld neustart da
lauf ts_grenze_setzen run restart-fehlt
check "Neustart scheitert: rc 1" "$RC" 1
hat "Neustart scheitert: benannt" "$AUS" "nicht neu gestartet"

# --- 7. Rueckbau ---------------------------------------------------------
feld rueck da
lauf ts_grenze_setzen run
check "Rueckbau: erst setzen" "$RC" 0
lauf ts_grenze_rueckbau run
check "Rueckbau: rc 0" "$RC" 0
check "Rueckbau: Drop-in weg" "$(dropin)" ""
[ -d "$R/etc/systemd/system/tailscaled.service.d" ] && bad "leeres Verzeichnis blieb stehen" || ok "Verzeichnis aufgeraeumt"
hat "Rueckbau: Dienst neu gestartet" "$(spur)" "systemctl restart tailscaled.service"

# Ohne Drop-in wird nicht geloescht und nichts gestartet.
feld ohne2 da
: >"$F/spur"
lauf ts_grenze_rueckbau run
check "Rueckbau ohne Drop-in: rc 0" "$RC" 0
hat "Rueckbau ohne Drop-in: sagt es" "$AUS" "nichts zurueckzubauen"
check "Rueckbau ohne Drop-in: kein systemctl" "$(spur)" ""

printf '\nErgebnis: %d ok, %d fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
