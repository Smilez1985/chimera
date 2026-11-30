"""Gegenprobe zu `tests/test_pytest_sammler.py` (Befund F5, 04.10.2026).

Ohne diese Gegenprobe wäre „pytest stürzt nicht ab" eine Behauptung: der
Test könnte auch dann grün sein, wenn das conftest fehlt und pytest aus
einem anderen Grund nichts sammelt.

Aufruf: python3 tests/gegenprobe_pytest_sammler.py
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
TEST = HIER / "test_pytest_sammler.py"

MUTATIONEN = [
    # 1. conftest weg -> der alte Zustand: INTERNALERROR beim Einsammeln.
    ("conftest-fehlt", "conftest.py", None, None,
     "conftest.py liegt im Projektwurzelverzeichnis"),
    # 2. Regel leer -> conftest liegt da, sammelt aber ein.
    ("regel-leer", "conftest.py",
     'collect_ignore_glob = ["tests/*.py"]',
     "collect_ignore_glob = []",
     "pytest endet mit INTERNALERROR"),
    # 3. conftest nimmt die falschen Dateien aus.
    ("falsches-muster", "conftest.py",
     'collect_ignore_glob = ["tests/*.py"]',
     'collect_ignore_glob = ["tests/nichts.py"]',
     "pytest endet mit INTERNALERROR"),
]


def lauf(projekt: Path) -> tuple[int, str]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TEST)], cwd=str(HIER),
                       env=env, capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    print("== Grundlauf (unverfaelscht) muss gruen sein")
    rc, out = lauf(ROOT)
    if rc != 0:
        print(out[-1200:])
        print("ABBRUCH: Der unveraenderte Lauf ist schon rot.")
        return 2
    # Ein uebersprungener Test ist NICHT gruen: ohne pytest sagt der Test
    # "uebersprungen" und endet mit 0 -- dann kann keine Verfaelschung ihn rot
    # machen, und die Gegenprobe meldet faelschlich "blieb gruen" (in der CI
    # am 30.11. passiert, dort fehlte pytest).
    if "uebersprungen" in out:
        print(out.strip()[-400:])
        print("ABBRUCH: der Test wurde uebersprungen (pytest fehlt) -- "
              "die Gegenprobe misst nichts.")
        return 2
    print("  ok    gruen (rc=0)")

    gut = schlecht = 0
    for name, datei, alt, neu, punkt in MUTATIONEN:
        # Fuer jede Mutation eine eigene Kopie des Projekts (conftest.py
        # liegt in der Wurzel, nicht in src/).
        td = Path(tempfile.mkdtemp(prefix="gp-f5-", dir="/var/tmp"))
        for teil in ("conftest.py", "tests"):
            quelle = ROOT / teil
            ziel = td / teil
            if quelle.is_dir():
                shutil.copytree(quelle, ziel)
            else:
                shutil.copy2(quelle, ziel)
        ziel_datei = td / datei
        if alt is None:
            ziel_datei.unlink()          # conftest weg
        else:
            text = ziel_datei.read_text(encoding="utf-8")
            if alt not in text:
                print(f"  FAIL  {name}: Muster steht nicht in {datei}")
                schlecht += 1
                shutil.rmtree(td, ignore_errors=True)
                continue
            ziel_datei.write_text(text.replace(alt, neu, 1), encoding="utf-8")

        # Der Test muss in der KOPIE laufen: er nimmt ROOT als Projektwurzel.
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, str(td / "tests" / "test_pytest_sammler.py")],
                           cwd=str(td / "tests"), env=env,
                           capture_output=True, text=True, timeout=600)
        aus = r.stdout + r.stderr
        getroffen = re.search(r"FAIL\s+" + re.escape(punkt), aus) is not None
        if r.returncode != 0 and getroffen:
            print(f"  ok    {name} -> rot an \"{punkt}\"")
            gut += 1
        else:
            print(f"  FAIL  {name}: nicht rot an \"{punkt}\" (rc={r.returncode})")
            for z in aus.splitlines():
                if "FAIL" in z:
                    print("        " + z.strip())
            schlecht += 1
        shutil.rmtree(td, ignore_errors=True)

    print()
    print(f"Gegenprobe: {gut}/{len(MUTATIONEN)} rot, {schlecht} gruen geblieben")
    return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
