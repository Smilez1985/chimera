"""Gegenprobe: Das Denkgesicht steht still oder wird gar nicht gewählt.

Zwei Verfälschungen an einer **Kopie** des Quellbaums (`CHIMERA_SRC`), damit
die echte Ablage unberührt bleibt:

1. **Die Räder stehen** (`zahnrad_winkel` liefert immer 0) — dann dreht im
   Denkgesicht nichts, und die Zusage „drehende Zahnräder" ist gebrochen.
2. **`denkt` wählt THINKING nicht mehr** (Reihenfolge getauscht) — dann sieht
   man beim Warten auf die Antwort wieder `CURIOUS`.

Aufruf: python3 tests/gegenprobe_denkblase.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
TEST = HIER / "test_denkblase.py"

VERFAELSCHUNGEN = [
    (
        "die Zahnräder stehen still",
        "src/chimera/render/avatar.py",
        "    return float(frame) * 0.12 * float(richtung)",
        "    return 0.0",
    ),
    (
        "denkt wählt THINKING nicht mehr",
        "src/chimera/agent/face.py",
        '    "denkt": ("THINKING", "CURIOUS", "IDLE"),',
        '    "denkt": ("CURIOUS", "IDLE"),',
    ),
]


def lauf(src: Path) -> int:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode


def main() -> int:
    print("=== Gegenprobe: Denkgesicht muss drehen und gewählt werden ===")
    if lauf(ROOT / "src") != 0:
        print("  FAIL  schon der unveränderte Baum fällt durch — Gegenprobe misst nichts")
        return 1
    gescheitert = 0
    with tempfile.TemporaryDirectory(prefix="gp-denk-") as tmp:
        for i, (name, datei, alt, neu) in enumerate(VERFAELSCHUNGEN):
            ziel = Path(tmp) / f"src{i}"
            shutil.copytree(ROOT / "src", ziel)
            pfad = ziel / Path(datei).relative_to("src")
            text = pfad.read_text()
            if alt not in text:
                print(f"  FAIL  Verfälschung {i + 1} greift nicht ({name}): Stelle fehlt")
                gescheitert += 1
                continue
            pfad.write_text(text.replace(alt, neu, 1))
            rc = lauf(ziel)
            if rc == 0:
                print(f"  FAIL  Verfälschung {i + 1} blieb grün ({name})")
                gescheitert += 1
            else:
                print(f"  ok    Verfälschung {i + 1} wird erkannt ({name})")
    if gescheitert:
        print(f"  FAIL  {gescheitert} Verfälschung(en) wurden nicht erkannt")
        return 1
    print("  0 FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
