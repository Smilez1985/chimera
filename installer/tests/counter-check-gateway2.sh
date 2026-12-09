#!/bin/sh
# Gegenprobe zu test-gateway.sh (Regel 9): je eine Zusage von lib/gateway.sh
# verfaelschen, der Test muss an der erwarteten Stelle rot werden.

set -eu

HERE="$(cd "$(dirname "$0")/.." && pwd)"
LIB="$HERE/lib/gateway.sh"
TEST="$HERE/tests/test-gateway.sh"
PASS=0; FAIL=0

# WO DIE PRUEFBAEUME LIEGEN (Befund 09.12.2026): Vorher in $TMPDIR, und das
# ist auf dem Geraet der **App-Cache** (/data/user/0/com.openminis.app/cache).
# Der wird von der App verwaltet und unter Platzdruck geleert -- mitten im
# Lauf. Ergebnis: "can't create ...: nonexistent directory", das Geruest
# verliert seinen Boden, und die Fehler danach sind Folgen, nicht Ursachen.
# GLOBAL sagt dasselbe: Pruefverzeichnisse gehoeren NICHT nach /tmp, sondern
# nach /var/tmp (kein tmpfs, keine Aufraeumroutine).
: "${CHIMERA_TESTDIR:=/var/tmp}"
[ -d "$CHIMERA_TESTDIR" ] || CHIMERA_TESTDIR="$HERE/.testtmp"
mkdir -p "$CHIMERA_TESTDIR" || { echo "kein brauchbares Testverzeichnis"; exit 1; }
# Reste eines abgebrochenen Laufs (SIGKILL laesst den Trap nicht laufen)
# wegraeumen -- aber nur die eigenen, und nur wenn niemand mehr laeuft.
if ! pgrep -f 'counter-check-gateway2' >/dev/null 2>&1; then
	rm -rf "$CHIMERA_TESTDIR"/chimera-gateway-gp.* 2>/dev/null || true
fi
G="$(mktemp -d "$CHIMERA_TESTDIR/chimera-gateway-gp.XXXXXX" 2>/dev/null)" || G=""
if [ -z "$G" ] || [ ! -d "$G" ]; then
	printf 'mktemp lieferte kein Testverzeichnis in %s\n' "$CHIMERA_TESTDIR"
	exit 2
fi
trap 'rm -rf "$G"' EXIT INT TERM

ok()  { PASS=$((PASS+1)); printf '  ok    %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }

printf '=== Gegenprobe Gateway, Teil 2 ===\n'

if CHIMERA_GATEWAY_LIB="$LIB" sh "$TEST" >"$G/basis.txt" 2>&1; then
	ok "unveraendert gruen"
else
	bad "unveraendert schon rot -- Gegenprobe nicht aussagekraeftig"
fi

mutation() {
	_m="$G/$1.sh"
	sed "$2" "$LIB" >"$_m"
	if cmp -s "$LIB" "$_m"; then bad "$1: Mutation griff nicht"; return; fi
	if CHIMERA_GATEWAY_LIB="$_m" sh "$TEST" >"$G/$1.txt" 2>&1; then
		bad "$1: Test blieb gruen"
	elif grep -q "FAIL  $3" "$G/$1.txt"; then
		ok "$1: rot bei '$3'"
	else
		bad "$1: rot, aber nicht bei '$3'"; grep 'FAIL' "$G/$1.txt" | head -3
	fi
}

# M16: Ablagen werden gar nicht angelegt.
# M5: Schleife nicht erkannt.
mutation schleife-uebersehen \
	's|err "Gateway aktiv, aber schon \$_ge_nr Mal neu gestartet -- Schleife."|info "ok"|; s|^\t\t\treturn 1 ;;$|\t\t\t: ;;|' \
	"Neustartschleife -> rc 1"

# M6: Nutzer mit Home (Gateway braucht keins).
mutation nutzer-mit-home \
	's|--no-create-home|--create-home|' \
	"Systemnutzer ohne Home angelegt"

# M7: Fremder Nutzer wird beim Rueckbau geloescht.
mutation fremden-nutzer-loeschen \
	's|manifest_has_exact nutzer "\$CHIMERA_GATEWAY_NUTZER" neu|manifest_has nutzer "$CHIMERA_GATEWAY_NUTZER"|' \
	"Rueckbau: fremder Nutzer bleibt"

# M8: Zweitlauf schaltet den Socket erneut ein.
mutation nicht-idempotent \
	's|if ! manifest_has dienst "\$CHIMERA_GATEWAY_SOCKETUNIT" \|\| \\|if true \|\| \\|' \
	"Zweitlauf schaltet nicht erneut ein"

# M9: Trockenlauf schreibt trotzdem.
mutation trockenlauf-schreibt \
	's|^	if is_dry_run; then$|	if false; then|' \
	"Trockenlauf"

# M10: Schritt 99 haengt den Agent-Dienst ans Gateway (Regel 5n verletzt).
mutation agent-haengt-am-gateway \
	's|^	log "Gateway-Nutzer"$|	echo "Requires=chimera-gateway.socket" >>"$_ge_dir/chimera.service"; log "Gateway-Nutzer"|' \
	"Agent-Dienst-Unit bleibt unberuehrt"

# M11: ReadWritePaths nennt config/ als Ganzes (Regel 5t: nur die Ablagen).
mutation config-ganz-schreibbar \
	's|^ReadWritePaths=-\$CHIMERA_CONFIG/anbieter|ReadWritePaths=-$CHIMERA_CONFIG -$CHIMERA_CONFIG/anbieter|' \
	"Dienst: config/ oder state/ als Ganzes schreibbar"

# M12: Katalog fehlt in ReadWritePaths.
mutation katalog-nicht-schreibbar \
	's| -\$CHIMERA_STATE/katalog||' \
	"Dienst: state/katalog fehlt in ReadWritePaths"

# M12b: Die Ablage der Freigaben fehlt (am Geraet 12.11. als "Read-only file
# system" aufgefallen, weil die Datei direkt in config/ lag).
mutation freigaben-nicht-schreibbar \
	's|-\$CHIMERA_CONFIG/freigaben ||' \
	"Dienst: config/freigaben fehlt in ReadWritePaths"

# M13: Schluesselordner offen statt 700.
mutation geheim-offen \
	's|chmod 700 "\$_ga_p"|chmod 755 "$_ga_p"|' \
	"Ablage config/geheim: Modus 700"

# M14: state/ fuer alle offen (Agent koennte das Manifest lesen, Regel 10r).
mutation state-offen \
	's|chmod 710 "\$(rootpath "\$CHIMERA_STATE")"|chmod 755 "$(rootpath "$CHIMERA_STATE")"|' \
	"state/ nur fuer das Gateway durchgaengig (710), Agent bleibt draussen (10r)"

# M15: Ablagen werden nicht ins Manifest geschrieben (Rueckbau fuende sie nicht).
mutation ablagen-nicht-im-manifest \
	's|manifest_has verzeich "\$_ga_d" \|\| manifest_record verzeich "\$_ga_d" ""|true|' \
	"Ablage config/anbieter im Manifest"

# M16: Ablagen werden gar nicht angelegt.
mutation ablagen-fehlen \
	's|^	gateway_ablagen \|\| return 2$|	true|' \
	"Ablage fehlt: config/anbieter"

# M17: Die Web-Module werden nicht kopiert (smilez, 09.12.2026: sie kommen aus
# dem Repo, nicht aus dem Binary). Dann fehlt am Ziel die neue chat.js.
# Anker OHNE '|' im Muster -- '|' ist das sed-Trennzeichen der anderen
# Mutationen. Deshalb hier '#' als Trenner und beide Zeichen bedacht:
# (Der erste Anlauf hatte '|' im Muster und traf nichts -- die Mutation lief
# ins Leere und blieb gruen. Regel "Ein Anker muss eindeutig sein".)
mutation module-fehlen \
	's#gateway_module || return 2#true#' \
	"Modul-Datei liegt am Ziel"

# M18: Der Pruefsummen-Vergleich faellt weg -- dann wird bei JEDEM Lauf
# kopiert und die Zusage "idempotent" ist nur noch ein Wort.
# Anker ist die halbe Bedingung, mit \[ fuer die eckige Klammer (in BRE ist
# eine nackte [ der Anfang einer Zeichenklasse und traefe nichts -- der erste
# Anlauf lief deshalb ins Leere und die Mutation blieb gruen).
mutation modul-nicht-idempotent \
	's#if \[ -f "\$_gm_p" \] && #if false \&\& #' \
	"zweiter Lauf kopiert nichts"

printf '\nErgebnis: %s ok, %s fehlgeschlagen\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
