#!/bin/sh
# Chimera installer -- Modul 29: temp_limit in der Bootkonfiguration.
#
# Der SoC drosselt bei `temp_limit` (Vorgabe 80/85 Grad C je Modell). Auf dem Pi
# stand `temp_limit=65` unter "Overclock" -- bewusst gesetzt, aber zu frueh:
# bei 39 Grad C Ruhetemperatur lag die Drosselung unterhalb der Code-Schwellen
# (Hitze 60/70, kritisch 80) und haette den Zustand "kritisch" nie entstehen
# lassen. **Entscheidung smilez, 29.11.2026: 75 Grad C.**
#
# Die Arbeit steht in lib/bootcfg.sh (pruefbar ohne Bootdatei,
# tests/test-temp.sh). **Das ist eine Bootdatei:** zeilenweise arbeiten,
# nur aktive Zeilen zaehlen, genau eine ersetzen, vorher sichern, danach
# nachlesen. Naeheres im Kopf der Bibliothek.
#
# Was dieser Schritt hinterlaesst (Manifest):
#   sicherung        <config.txt>.chimera-<zeit>.bak   (immer, vor jeder Aenderung)
#   zeile            <config.txt>  neu:temp_limit=75   (nur wenn angehaengt)
#   zeile_getauscht  <config.txt>  alt:temp_limit=65   (nur wenn ersetzt)
#
# Kein Neustart: `temp_limit` liest die Firmware beim Start.
#
# Exitcode:
#   0  gesetzt, schon gesetzt, oder keine Bootkonfiguration vorhanden
#   1  Befund: geschrieben, aber nicht wie erwartet -- Sicherung ist der Weg
#   2  abgebrochen: Datei unlesbar, mehrere aktive Zeilen, nicht schreibbar

set -eu

_HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$_HERE/lib/common.sh"
. "$_HERE/lib/manifest.sh"
. "$_HERE/lib/network.sh"
. "$_HERE/lib/bootcfg.sh"

CHIMERA_STEP="29-temp"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "temp" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "temp_limit (Bootkonfiguration, ${CHIMERA_TEMP_LIMIT} C)"
log ""

# Im Trockenlauf und mit gesetzter Wurzel (Tests) wird nichts am echten
# System geaendert -- dann braucht es auch keine Verwalterrechte.
if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Die Bootkonfiguration zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
temp_limit_setzen
rc=$?
set -e

log ""
case "$rc" in
	0) log "Ergebnis: temp_limit ist ${CHIMERA_TEMP_LIMIT} C (oder war es schon)." ;;
	1) warn "Ergebnis: geschrieben, aber nicht bestaetigt -- Sicherung daneben." ;;
	*) err "Ergebnis: abgebrochen, Datei unberuehrt." ;;
esac
log_close "$rc"
exit "$rc"
