#!/bin/sh
# Chimera installer -- Modul 28: PSI in die Kernel-Kommandozeile.
#
# `speicherlage.rs` misst den Speicherdruck ueber `/proc/pressure/memory`.
# Diese Datei existiert nur, wenn der Kernel mit `psi=1` gestartet wurde;
# ohne sie faellt die Messung still auf MemAvailable zurueck. Auf dem Pi
# steht `psi=1` seit 29.11.2026 von Hand in `/boot/firmware/cmdline.txt`
# (mit Sicherung daneben) -- ein frisch aufgesetztes Geraet hat es nicht.
#
# Die Arbeit steht in lib/cmdline.sh (pruefbar ohne Hardware und ohne
# Bootdatei, tests/test-psi.sh). **Das ist eine Bootdatei:** nur anhaengen,
# vorher sichern, genau eine Zeile voraussetzen, danach nachlesen. Naeheres
# im Kopf der Bibliothek.
#
# Was dieser Schritt hinterlaesst:
#   cmdline.txt  "... psi=1"
#   <cmdline>.chimera-<zeit>.bak  Sicherung, im Manifest vermerkt
# Der Rueckbau (uninstaller/steps/28-remove-psi.sh) nimmt nur das Wort
# wieder heraus; andere Aenderungen des Nutzers bleiben stehen.
#
# Kein Neustart: PSI ist eine Startoption und gilt ab dem naechsten Start.
# Der Installer startet dafuer nichts neu -- ein Geraet ungefragt
# durchstarten waere genau der Fehler vom 29.11.2026 (Bootloop).
#
# Exitcode:
#   0  gesetzt, schon gesetzt, oder keine Kommandozeile vorhanden
#   1  Befund: geschrieben, aber nicht wie erwartet -- Sicherung ist der Weg
#   2  abgebrochen: Datei mehrzeilig/leer oder nicht schreibbar

set -eu

_HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$_HERE/lib/common.sh"
. "$_HERE/lib/manifest.sh"
. "$_HERE/lib/network.sh"
. "$_HERE/lib/cmdline.sh"

CHIMERA_STEP="28-psi"; export CHIMERA_STEP

[ -n "${CHIMERA_LOGFILE:-}" ] || log_open "psi" || \
	warn "Kein Protokoll moeglich -- Lauf wird nicht festgehalten."

log "PSI (Kernel-Kommandozeile)"
log ""

# Im Trockenlauf und mit gesetzter Wurzel (Tests) wird nichts am echten
# System geaendert -- dann braucht es auch keine Verwalterrechte.
if ! is_dry_run && [ -z "${CHIMERA_ROOT:-}" ] && [ "$(id -u)" != 0 ]; then
	err "Die Kernel-Kommandozeile zu aendern geht nur als Verwalter."
	err "  sudo sh $0"
	log_close 2; exit 2
fi

set +e
cmdline_psi_einrichten
rc=$?
set -e

log ""
case "$rc" in
	0) log "Ergebnis: PSI ist gesetzt (oder war es schon)." ;;
	1) warn "Ergebnis: geschrieben, aber nicht bestaetigt -- Sicherung daneben." ;;
	*) err "Ergebnis: abgebrochen, Datei unberuehrt." ;;
esac
log_close "$rc"
exit "$rc"
