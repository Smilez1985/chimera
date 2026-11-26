"""Gegenprobe: LED-Muster lügen oder verschlucken Zeichen.

Drei Verfälschungen an einer **Kopie** des Quellbaums (`CHIMERA_SRC`):

1. **Unbekannte Morsezeichen werden verschluckt** — ein Tippfehler sähe dann
   wie ein anderes Signal aus.
2. **Jedes Zeichen bekommt die Wortpause** — Wort und Zeichen wären nicht
   mehr unterscheidbar, jedes Einzelwort hinge 1,4 s nach.
3. **Unbekannte Muster fallen still auf Dauerlicht zurück** — dann zeigt die
   LED bei einem Tippfehler im Zustandsnamen ein falsches, aber „gültiges"
   Bild.

Aufruf: python3 tests/gegenprobe_led_muster.py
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
TEST = HIER / "test_led_muster.py"

VERFAELSCHUNGEN = [
    (
        "unbekanntes Morsezeichen wird verschluckt",
        "src/chimera/display/led_muster.py",
        '                raise KeyError(f"kein Morsezeichen für {bu!r}")',
        '                continue',
    ),
    (
        "jedes Wort bekommt die Wortpause",
        "src/chimera/display/led_muster.py",
        "        if schritte and wi + 1 < len(woerter):",
        "        if schritte:",
    ),
    (
        "unbekanntes Muster zeigt Dauerlicht",
        "src/chimera/display/led_muster.py",
        '    if name not in MUSTER:\n        raise KeyError(f"unbekanntes Muster {name!r}")\n    schritte = MUSTER[name]',
        '    if name not in MUSTER:\n        return farbe\n    schritte = MUSTER[name]',
    ),
]


def lauf(src: Path) -> int:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode


def main() -> int:
    print("=== Gegenprobe: LED-Muster und Morse ===")
    if lauf(ROOT / "src") != 0:
        print("  FAIL  schon der unveränderte Baum fällt durch — Gegenprobe misst nichts")
        return 1
    gescheitert = 0
    with tempfile.TemporaryDirectory(prefix="gp-led-") as tmp:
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
            if lauf(ziel) == 0:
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
