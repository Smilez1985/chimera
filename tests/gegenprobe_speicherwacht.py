"""Gegenprobe: Die Speicherwacht warnt falsch oder gar nicht.

Drei Verfälschungen an einer **Kopie** des Quellbaums (`CHIMERA_SRC`):

1. **Ohne Hysterese** — kaum ist der Speicher wieder über der Warnschwelle,
   gilt alles als frei; mit einem Verbraucher, der um die Schwelle pendelt,
   springt das Gesicht im Takt.
2. **`speicher` ist kein harter Zustand mehr** — dann bricht die Warnung keine
   Haltezeit, und ein laufender Ausdruck verdeckt sie.
3. **Unmessbar gilt als Alarm** — eine fehlende `/proc/meminfo` würde Daueralarm
   auslösen; die Regel sagt: nicht messbar ist kein Befund.

Aufruf: python3 tests/gegenprobe_speicherwacht.py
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
TEST = HIER / "test_speicherwacht.py"

VERFAELSCHUNGEN = [
    (
        "Hysterese entfernt (Gesicht flattert)",
        "src/chimera/app.py",
        "    if war and mb >= SPEICHER_FREI_MB:\n        return (\"wartet\", False)",
        "    if mb >= SPEICHER_WARN_MB:\n        return (\"wartet\", False)",
    ),
    (
        "speicher ist kein harter Zustand",
        "src/chimera/agent/face.py",
        'HARD_STATES = {"verwirrt", "fehler", "speicher", "heiss"}',
        'HARD_STATES = {"verwirrt", "fehler", "heiss"}',
    ),
    (
        "unmessbar gilt als Alarm",
        "src/chimera/app.py",
        "    if mb is None:\n        return (None if not war else \"speicher\", war)",
        "    if mb is None:\n        return (\"speicher\", True)",
    ),
    # Hitzewacht: schon die Vorstufe wird als Zustand gemeldet.
    (
        "Hitze gilt schon ab 70 °C als kritisch",
        "src/chimera/app.py",
        "    if celsius >= HITZE_KRITISCH_C:",
        "    if celsius >= HITZE_FREI_C:",
    ),
]


def lauf(src: Path) -> int:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode


def main() -> int:
    print("=== Gegenprobe: Speicherwarnung muss warnen, ohne zu flattern ===")
    if lauf(ROOT / "src") != 0:
        print("  FAIL  schon der unveränderte Baum fällt durch — Gegenprobe misst nichts")
        return 1
    gescheitert = 0
    with tempfile.TemporaryDirectory(prefix="gp-ram-") as tmp:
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
