"""Rahmen um tests/js/chat_denktext.mjs (Denktext im Web-Chat).

Ohne `node` uebersprungen, nicht gruen.

Aufruf: python3 tests/test_chat_denktext_js.py
"""


from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
JS = HIER / "js" / "chat_denktext.mjs"

#: Der Pruefling -- die Pfadkette ist Absicht: daraus leitet
#: `tools/testauswahl.py` ab, wann dieser Test laufen muss.
MODUL = (HIER.parent / "rust" / "crates" / "gateway" / "web" / "module"
         / "chat" / "chat.js")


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
