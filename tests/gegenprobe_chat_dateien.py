"""Gegenprobe zu `tests/test_chat_dateien.py` (@-Dateireferenz, 20.12.2026).

Drei Verfälschungen in einer Kopie von `src/` (CHIMERA_SRC zeigt darauf):

1. `at_pfade` ohne Wortanfang — eine Mail-Adresse würde zur Dateireferenz.
2. `dateien_lesen` ohne Heim-Grenze — `@../etc/passwd` würde gelesen.
3. `ask` gibt die Anhänge nicht weiter — der Text steht da, der Inhalt fehlt.

Aufruf: python3 tests/gegenprobe_chat_dateien.py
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
TEST = HIER / "test_chat_dateien.py"
SESSION = "chimera/agent/session.py"

MUTATIONEN = [
    (
        "at-pfade-ohne-wortanfang",
        'for m in re.finditer(r"(?:^|\\s)@([^\\s@]+)", str(text or "")):',
        'for m in re.finditer(r"@([^\\s@]+)", str(text or "")):',
        "at_pfade: Mail ist keine Referenz",
    ),
    (
        "heim-grenze-weg",
        """            try:
                ziel.relative_to(heim)
            except ValueError:
                continue""",
        """            pass""",
        "dateien_lesen: .. bleibt draußen",
    ),
    (
        "ask-gibt-keine-dateien-weiter",
        "                                        dateien=dateien or None, **kwargs)",
        "                                        **kwargs)",
        "ask: dateien übergeben",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-dateien-") as tmp:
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
            p = kopie / SESSION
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
        print("Gegenprobe: %d/%d rot, %d grün geblieben" % (gut, len(MUTATIONEN), schlecht))
        return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
