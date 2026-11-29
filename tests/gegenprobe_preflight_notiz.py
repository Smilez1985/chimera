"""Gegenprobe zu `tests/test_preflight_notiz.py` (Befund F1, 04.10.2026).

Jede Zusage in einer Kopie des Quellbaums verfaelschen; der Test muss an der
erwarteten Stelle rot werden. Ohne diese Gegenprobe waere „die Notiz kommt
an" eine Behauptung: der Test koennte auch dann gruen sein, wenn `preflight`
gar nichts notiert.

Aufruf: python3 tests/gegenprobe_preflight_notiz.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
SRC = ROOT / "src"
TEST = HIER / "test_preflight_notiz.py"
LOOP = "chimera/agent/loop.py"
PRE = "chimera/agent/preflight.py"

MUTATIONEN = [
    ("notiz-faellt-weg",
     LOOP,
     '''            out = ("Hinweis zu den Argumenten: " + "; ".join(notizen)
                   + "\\n\\n" + out)''',
     '''            pass''',
     "Notiz hängt an der Werkzeugnachricht"),
    ("kein-preflight-im-nativen-weg",
     LOOP,
     '''        if spec is not None:
            try:
                args, notizen = preflight_notiert(spec.spec, args)''',
     '''        if False:
            try:
                args, notizen = preflight_notiert(spec.spec, args)''',
     "genau eine Notiz im Verlauf"),
    ("preflight-notiert-nichts",
     PRE,
     '''    return args, list(rep.steps)''',
     '''    return args, []''',
     "genau eine Notiz im Verlauf"),
]


def lauf(cwd: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(cwd), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TEST)], cwd=str(HIER),
                       env=env, capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    print("== Grundlauf (unverfaelscht) muss gruen sein")
    rc, out = lauf(SRC)
    if rc != 0:
        print(out[-1500:])
        print("ABBRUCH: Der unveraenderte Lauf ist schon rot.")
        return 2
    print("  ok    gruen (rc=0)")

    gut = schlecht = 0
    for name, datei, alt, neu, punkt in MUTATIONEN:
        td = Path(tempfile.mkdtemp(prefix="gp-f1-", dir="/var/tmp"))
        baum = td / "src"
        shutil.copytree(SRC, baum, dirs_exist_ok=True)
        ziel = baum / datei
        text = ziel.read_text(encoding="utf-8")
        if alt not in text:
            print(f"  FAIL  {name}: Muster steht nicht in {datei}")
            schlecht += 1
            shutil.rmtree(td, ignore_errors=True)
            continue
        ziel.write_text(text.replace(alt, neu, 1), encoding="utf-8")
        rc, out = lauf(baum)
        getroffen = re.search(r"FAIL\s+" + re.escape(punkt), out) is not None
        if rc != 0 and getroffen:
            print(f"  ok    {name} -> rot an \"{punkt}\"")
            gut += 1
        else:
            print(f"  FAIL  {name}: nicht rot an \"{punkt}\" (rc={rc})")
            for z in out.splitlines():
                if "FAIL" in z:
                    print("        " + z.strip())
            schlecht += 1
        shutil.rmtree(td, ignore_errors=True)

    print()
    print(f"Gegenprobe: {gut}/{len(MUTATIONEN)} rot, {schlecht} gruen geblieben")
    return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
