"""Rahmen um `tests/js/wahl_module.mjs`: Kette anlegen, Suchquellen setzen.

Ohne `node` **übersprungen**, nicht grün: ein Test, der ohne Werkzeug nichts
prüft und trotzdem Erfolg meldet, ist die Sorte Zusage, die später niemand
nachsehen kann.

Aufruf: python3 tests/test_wahl_modul_js.py
Gegenprobe: python3 tests/gegenprobe_wahl_module.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
JS = HIER / "js" / "wahl_module.mjs"


def main() -> int:
    print("=== Modul Modelle: Kette anlegen und Suchquellen (JS) ===")
    node = shutil.which("node")
    if not node:
        print("  uebersprungen: node nicht vorhanden -- nicht geprueft")
        return 0
    if not JS.is_file():
        print(f"  FAIL  Testdatei fehlt: {JS}")
        return 1
    p = subprocess.run([node, str(JS)], capture_output=True, text=True,
                       timeout=120)
    for zeile in (p.stdout or "").rstrip().splitlines():
        print(zeile)
    if p.stderr:
        print(p.stderr.rstrip())
    return 0 if p.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
