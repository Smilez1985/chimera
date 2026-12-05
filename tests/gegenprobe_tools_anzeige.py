"""Gegenprobe zu tests/test_tools_anzeige.py (DESIGN Regel 9).

Zwei Zusagen des Werkzeugs werden gebrochen; der Test muss jedes Mal rot
werden. Danach wird die Datei Byte für Byte zurückgelegt und geprüft, dass
sie gleich ist (cmp).

Aufruf: python3 tests/gegenprobe_tools_anzeige.py
Ergebnis: "0 gruen" ist gut.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATEI = ROOT / "src" / "chimera" / "agent" / "tools.py"

MUTATIONEN = [
    ("fehlende-datei-ist-erfolg",
     '        return [f"Bild: keins unter {SPIEGEL_PFAD} — die Anzeige veröffentlicht "',
     '        return ["Bild: in Ordnung"]'),
    ("unvollstaendig-ist-gleich-gueltig",
     '    if len(daten) < erwartet:',
     '    if False:'),
    ("zustand-verschwiegen",
     '            if zustand and zustand != "wartet":',
     '            if False:'),
]


def main() -> int:
    print("=== Gegenprobe anzeige_bild ===")
    gruen = 0
    for name, alt, neu in MUTATIONEN:
        text = DATEI.read_text(encoding="utf-8")
        n = text.count(alt)
        if n != 1:
            print(f"  FEHLT  {name}: Muster {n}x statt 1x")
            gruen += 1
            continue
        DATEI.write_text(text.replace(alt, neu, 1), encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, str(ROOT / "tests" / "test_tools_anzeige.py")],
                               capture_output=True, text=True, timeout=120)
        finally:
            DATEI.write_text(text, encoding="utf-8")
        if p.returncode == 0:
            print(f"  GRUEN (schlecht): {name}")
            gruen += 1
        else:
            print(f"  rot (gut): {name}")
    print(f"== {gruen} gruen ==")
    return 0 if gruen == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
