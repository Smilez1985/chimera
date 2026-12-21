"""Gegenprobe zu `tests/test_entscheidungsprotokoll.py` (21.12.2026).

Zwei Verfälschungen in einer Kopie von `src/` (CHIMERA_SRC zeigt darauf):

1. Der Vergleich fehlt — jede Meldung schreibt eine Zeile (aus dem
   „einmal je Wechsel" wird ein Protokoll je Takt).
2. Die Signatur lässt die Quelle weg — ein Wechsel des Auslösers bei
   gleichem Zustand und Ausdruck bliebe unsichtbar.

Aufruf: python3 tests/gegenprobe_entscheidungsprotokoll.py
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
SRC = ROOT / "src"
TEST = HIER / "test_entscheidungsprotokoll.py"
FACE = "chimera/agent/face.py"

MUTATIONEN = [
    (
        "vergleich-entfernt",
        '''        if sig == self._letzte_signatur:
            return''',
        '''        if False:
            return''',
        "gleiche Signatur: keine neue Zeile",
    ),
    (
        "signatur-ohne-quelle",
        '''    return "%s|%s|%s" % (zustand or "wartet", mood or "-", quelle or "-")''',
        '''    return "%s|%s" % (zustand or "wartet", mood or "-")''',
        "Quelle zaehlt mit",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-protokoll-") as tmp:
        kopie = Path(tmp) / "src"
        shutil.copytree(SRC, kopie)
        rc, aus = lauf(kopie)
        if rc != 0:
            print("ROT  Grundlauf schon rot — Gegenprobe nicht aussagekräftig")
            print(aus[-800:])
            return 1
        print("ok   unverändert grün")

        gut = schlecht = 0
        for name, alt, neu, punkt in MUTATIONEN:
            p = kopie / FACE
            s = p.read_text(encoding="utf-8")
            if s.count(alt) != 1:
                print("ROT  %s: Anker nicht eindeutig (%d)" % (name, s.count(alt)))
                schlecht += 1
                continue
            p.write_text(s.replace(alt, neu, 1), encoding="utf-8")
            rc, aus = lauf(kopie)
            p.write_text(s, encoding="utf-8")
            if rc != 0 and ("FAIL" in aus) and punkt in aus:
                print("ok   %s → rot an „%s“" % (name, punkt))
                gut += 1
            else:
                print("ROT  %s: nicht rot an „%s“ (rc=%d)" % (name, punkt, rc))
                for z in aus.splitlines():
                    if "FAIL" in z:
                        print("       " + z.strip())
                schlecht += 1
        print("Gegenprobe: %d/%d rot, %d grün geblieben"
              % (gut, len(MUTATIONEN), schlecht))
        return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
