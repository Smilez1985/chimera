#!/bin/sh
# Chimera installer -- Modul 31: Speichergrenze fuer tailscaled.
#
# `tailscaled` (Go) war auf dem Pi mit 42,6 MB RSS der zweitgroesste Posten.
# Mit GOMEMLIMIT/GOGC sinkt er auf 37,8 MB (gemessen 29.11.2026). Bis dahin
# stand das von Hand in /etc/systemd/system/tailscaled.service.d/ -- also weg
# beim naechsten Neuaufsetzen. Darum hier.
#
# Die Arbeit steht in lib/tailscale_grenze.sh (pruefbar ohne systemd,
# installer/tests/test-tailscale-grenze.sh). Der Schritt ist idempotent: steht
# der Drop-in mit demselben Inhalt, wird weder geschrieben noch neu gestartet
# (ein Neustart kappt kurz das Tailnet).
#
# Was dieser Schritt hinterlaesst:
#   <drop-in>  /etc/systemd/system/tailscaled.service.d/gomemlimit.conf
#
# Exitcode:
#   0  gesetzt, schon gesetzt, oder kein tailscaled vorhanden
#   1  Befund: geschrieben, aber nicht wirksam nachgewiesen
#   2  abgebrochen: Pfad nicht schreibbar

set -eu

_HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$_HERE/lib/common.sh"
. "$_HERE/lib/manifest.sh"
. "$_HERE/lib/tailscale_grenze.sh"

CHIMERA_STEP="31-tailscale"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "tailscale" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "Speichergrenze tailscaled"
log ""

if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Eine systemd-Einheit zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
ts_grenze_setzen
rc=$?
set -e

log ""
case "$rc" in
	0) log "Ergebnis: tailscaled ist begrenzt (oder war es schon)." ;;
	1) warn "Ergebnis: geschrieben, aber nicht bestaetigt -- siehe oben." ;;
	*) err "Ergebnis: abgebrochen, nichts geaendert." ;;
esac
log_close "$rc"
exit "$rc"
