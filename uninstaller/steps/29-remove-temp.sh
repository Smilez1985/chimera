#!/bin/sh
# Gegenstueck zu installer/steps/29-temp.sh (Regel "Jeder
# Installationsschritt hat sein Gegenstueck").
#
# Was Schritt 29 hinterlaesst, steht im Manifest:
#   zeile_getauscht  <config.txt>  alt:temp_limit=65   (Wert ersetzt)
#   zeile            <config.txt>  neu:temp_limit=75   (Zeile angehaengt)
#
# Zurueckgenommen wird genau diese eine Zeile: ein ersetzter Wert bekommt
# seinen alten Text zurueck, eine angehaengte Zeile verschwindet. **Nicht**
# die Datei aus der Sicherung -- sonst gingen spaetere Aenderungen des
# Nutzers an anderen Zeilen verloren (derselbe Fehler, den der PSI-Rueckbau
# vermeidet).
#
# Exitcode: 0 in Ordnung, 1 Befund, 2 abgebrochen.

set -eu

_HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$_HERE/installer/lib/common.sh"
. "$_HERE/installer/lib/manifest.sh"
. "$_HERE/installer/lib/network.sh"
. "$_HERE/installer/lib/bootcfg.sh"

# Der Manifest-Eintrag traegt den Modulnamen des Einbaus (29-temp).
CHIMERA_STEP="29-temp"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "remove-temp" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "temp_limit zuruecknehmen"

if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Die Bootkonfiguration zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
temp_limit_rueckbau
rc=$?
set -e

log_close "$rc"
exit "$rc"
