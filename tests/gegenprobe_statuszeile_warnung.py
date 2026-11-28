"""Gegenprobe zu test_statuszeile_warnung.py (Regel 9).

Drei Zusagen werden einzeln aus einer KOPIE des Quellbaums entfernt; der Test
muss an der erwarteten Stelle rot werden:

1. `speicher` fehlt im Katalog der Zeile (dann warnt nur die LED).
2. Der Rueckweg fehlt (die Warnung bliebe nach dem Ende stehen).
3. Die Laufzeit fehlt (eine vergessene Ruecknahme leuchtet fuer immer).

Aufruf: python3 tests/gegenprobe_statuszeile_warnung.py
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
TEST = HIER / "test_statuszeile_warnung.py"

VERFAELSCHUNGEN = [
    (
        "speicher fehlt im Katalog",
        "src/chimera/display/statusline.py",
        '    "speicher":       950,  # Arbeitsspeicher knapp (DESIGN, "Speicherwacht")\n',
        "",
        "Quelle 'speicher' fehlt",
    ),
    (
        "kein Rueckweg",
        "src/chimera/app.py",
        "            else:\n                self.statusline.zuruecknehmen(quelle)",
        "            else:\n                pass",
        "nach dem Ende ist die Warnung weg",
    ),
    (
        "keine Laufzeit",
        "src/chimera/app.py",
        "                self.statusline.melden(quelle, text, jetzt_ms=jetzt,\n                                       laufzeit_ms=300_000)",
        "                self.statusline.melden(quelle, text, jetzt_ms=jetzt)",
        "nach 300 s ist sie von selbst weg",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src))
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode, p.stdout + p.stderr


def main() -> int:
    print("=== Gegenprobe: Warnungen auf der Statuszeile ===")
    if lauf(ROOT / "src")[0] != 0:
        print("  FAIL  schon der unveraenderte Baum faellt durch — Gegenprobe misst nichts")
        return 1
    print("  ok    unveraendert gruen")
    gescheitert = 0
    with tempfile.TemporaryDirectory(prefix="gp-zeile-") as tmp:
        for i, (name, datei, alt, neu, erwartet) in enumerate(VERFAELSCHUNGEN):
            ziel = Path(tmp) / f"src{i}"
            shutil.copytree(ROOT / "src", ziel)
            pfad = ziel / Path(datei).relative_to("src")
            text = pfad.read_text()
            if alt not in text:
                print(f"  FAIL  Verfaelschung {i + 1} greift nicht ({name}): Stelle fehlt")
                gescheitert += 1
                continue
            pfad.write_text(text.replace(alt, neu, 1))
            rc, aus = lauf(ziel)
            if rc == 0:
                print(f"  FAIL  Verfaelschung {i + 1} blieb gruen ({name})")
                gescheitert += 1
            elif erwartet in aus:
                print(f"  ok    Verfaelschung {i + 1} wird erkannt ({name})")
            else:
                print(f"  FAIL  Verfaelschung {i + 1} rot, aber nicht bei '{erwartet}'")
                gescheitert += 1
    if gescheitert:
        print(f"  FAIL  {gescheitert} Verfaelschung(en) nicht erkannt")
        return 1
    print("  0 FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
