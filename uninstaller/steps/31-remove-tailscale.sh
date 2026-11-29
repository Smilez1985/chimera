#!/bin/sh
# Gegenstueck zu installer/steps/31-tailscale.sh.
#
# Nimmt den Drop-in fuer die Speichergrenze wieder weg und startet tailscaled
# neu. Ohne Drop-in wird nichts angefasst (und das gesagt).
#
# Exitcode: 0 in Ordnung, 1 Befund, 2 abgebrochen.

set -eu

_HERE="$(cd "$(dirname "$0")/../.." && pwd)"
. "$_HERE/installer/lib/common.sh"
. "$_HERE/installer/lib/manifest.sh"
. "$_HERE/installer/lib/tailscale_grenze.sh"

CHIMERA_STEP="31-tailscale"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "remove-tailscale" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "Speichergrenze tailscaled zuruecknehmen"

if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Eine systemd-Einheit zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
ts_grenze_rueckbau
rc=$?
set -e
log_close "$rc"
exit "$rc"
