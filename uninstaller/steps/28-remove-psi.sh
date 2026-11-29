#!/bin/sh
# Gegenstueck zu installer/steps/28-psi.sh (Regel "Jeder
# Installationsschritt hat sein Gegenstueck").
#
# Was Schritt 28 hinterlaesst, steht im Manifest:
#   sicherung  <cmdline>.chimera-<zeit>.bak   <cmdline.txt>
#
# Zurueckgenommen wird **nur das Wort** `psi=1`, nicht die ganze Datei:
# alles andere in der Kommandozeile gehoert dem Nutzer und bleibt Zeichen
# fuer Zeichen stehen. Die Sicherung bleibt als Datei liegen und wird
# benannt -- sie ist der Weg zurueck, wenn beim Rueckbau etwas schiefgeht.
#
# Ohne Sicherungs-Eintrag wird nichts angefasst (ein Rueckbau, der raet,
# ist schlimmer als keiner).
#
# Exitcode: 0 in Ordnung, 1 Befund, 2 abgebrochen.

set -eu

_HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$_HERE/installer/lib/common.sh"
. "$_HERE/installer/lib/manifest.sh"
. "$_HERE/installer/lib/network.sh"
. "$_HERE/installer/lib/cmdline.sh"

# Der Manifest-Eintrag traegt den Modulnamen des Einbaus (28-psi), nicht den
# des Rueckbaus.
CHIMERA_STEP="28-psi"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "remove-psi" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "PSI zuruecknehmen"

if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Die Kernel-Kommandozeile zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
cmdline_psi_rueckbau
rc=$?
set -e

log_close "$rc"
exit "$rc"
