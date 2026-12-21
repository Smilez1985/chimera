"""Gegenprobe zu `tests/test_chat_befehle.py` (eigene Befehlsdateien, 21.12.2026).

Zwei Verfälschungen in einer Kopie von `src/` (CHIMERA_SRC zeigt darauf):

1. Frontmatter wird nicht ausgewertet — die `description:` geht verloren,
   der Menü-Eintrag bliebe ohne Beschreibung.
2. Der Ordner liest jede Datei (`*`) statt nur `*.md` — `notiz.txt` würde
   zum Befehl.

Aufruf: python3 tests/gegenprobe_chat_befehle.py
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
TEST = HIER / "test_chat_befehle.py"
SESSION = "chimera/agent/session.py"

MUTATIONEN = [
    (
        "frontmatter-ignoriert",
        '''                    if k.strip().lower() in ("description", "beschreibung"):
                        beschreibung = v.strip().strip('"').strip("'")''',
        '''                    if False:
                        beschreibung = v.strip().strip('"').strip("'")''',
        "Beschreibung aus dem Frontmatter",
    ),
    (
        "alle-dateien-statt-md",
        '''        for pfad in sorted(ordner.glob("*.md")):''',
        '''        for pfad in sorted(ordner.glob("*")):''',
        "zwei md-Befehle",
    ),
]


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(src), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, str(TEST)], capture_output=True,
                       text=True, env=env, timeout=300)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="gp-befehle-") as tmp:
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
