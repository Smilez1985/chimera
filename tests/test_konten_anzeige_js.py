"""JS-Test der Guthaben- und Verbrauchsanzeige im Konten-Modul (ohne Browser).

Warum es diesen Rahmen gibt: `konten.js` ist eine Web-Komponente. Die Anzeige
war bis 11.12.2026 nur von Hand im Browser geprüft (ROADMAP: „Der JS-Test für
die Guthaben- und Verbrauchsanzeige fehlt"). Was dort gezeigt wird, ist reine
Rechnung — Betrag, Euro-Wert in Klammern, Kurszeile, „Gesamt" je Anbieter,
Verbrauchstabelle mit Balken — also ohne Browser prüfbar.

Dieser Python-Rahmen existiert nur, damit die vorhandene CI-Schleife
(`for t in tests/test_*.py`) den JS-Test mitnimmt, ohne eine zweite
Werkzeugkette mit eigener Ansteuerung zu bauen.

Ohne `node` ist der Test **übersprungen**, nicht grün: Eine fehlende
Voraussetzung ist kein Beweis.

Aufruf: python3 tests/test_konten_anzeige_js.py
Gegenprobe: python3 tests/gegenprobe_konten_anzeige.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
JS = HIER / "js" / "konten_anzeige.mjs"

#: Der Pruefling -- die Pfadkette ist Absicht: daraus leitet
#: `tools/testauswahl.py` ab, wann dieser Test laufen muss.
MODUL = (HIER.parent / "rust" / "crates" / "gateway" / "web" / "module"
         / "konten" / "konten.js")


def main() -> int:
    print("=== Konten: Guthaben- und Verbrauchsanzeige (JS) ===")
    node = shutil.which("node")
    if not node:
        print("  uebersprungen: node nicht vorhanden -- nicht geprueft")
        return 0
    if not JS.is_file():
        print(f"  FAIL  Testdatei fehlt: {JS}")
        return 1
    if not MODUL.is_file():
        print(f"  FAIL  Pruefling fehlt: {MODUL}")
        return 1
    p = subprocess.run([node, str(JS)], capture_output=True, text=True, timeout=180)
    sys.stdout.write(p.stdout)
    if p.stderr:
        sys.stdout.write(p.stderr)
    if p.returncode != 0:
        print("  FAIL  node-Test rot")
        return 1
    if "\n  FAIL" in p.stdout:
        # Doppelt gesichert: Ein Lauf, der eine gerissene Pruefung meldet und
        # trotzdem 0 zurueckgibt, waere stiller Erfolg. (Nicht auf "FAIL"
        # schlechthin pruefen -- die Schlusszeile heisst "0 FAIL".)
        print("  FAIL  Ausgabe nennt FAIL, rc war aber 0")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
