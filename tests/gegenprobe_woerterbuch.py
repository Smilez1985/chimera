"""Gegenprobe zu `tests/test_woerterbuch.py` (LTSC, verlustfreies Wörterbuch).

Jede Zusage wird in einer **Kopie** des Quellbaums verfälscht; der Test muss
an der erwarteten Stelle rot werden (`CHIMERA_SRC` zeigt auf die Kopie).

Aufruf: python3 tests/gegenprobe_woerterbuch.py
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
TEST = HIER / "test_woerterbuch.py"

WB = "chimera/agent/woerterbuch.py"

MUTATIONEN = [
    (
        "loest-nicht-auf",
        WB,
        "            text = text.replace(_makro(i), ph)",
        "            text = text",
        "verlustfrei: aufloesen(ersetzen(t)) == t",
    ),
    (
        "kollision-ignoriert",
        WB,
        "    if any(_MAKRO.search(t) for t in arbeit):\n        return []                     # Makro-Form kommt im Text schon vor",
        "    if False:\n        return []",
        "Kollision: keine Tabelle",
    ),
    (
        "kopf-ohne-makro",
        WB,
        '''        zeilen.append("%s = «%s»" % (_makro(i), ph.replace("\\n", "\\\\n")))''',
        '''        zeilen.append("%s = «%s»" % ("", ph.replace("\\n", "\\\\n")))''',
        "Kopf hat [w1]",
    ),
    (
        "verlauf-kopie-ist-original",
        WB,
        "        neu = dict(m)",
        "        neu = m",
        "Original unverändert",
    ),
]


def kopiere(ziel: Path) -> None:
    shutil.copytree(SRC, ziel, dirs_exist_ok=True)


def lauf(cwd: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_SRC=str(cwd), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TEST)], cwd=str(HIER),
                       env=env, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    if not TEST.exists():
        print(f"FEHLT: {TEST}")
        return 2

    print("== Grundlauf (unverfälscht) muss grün sein")
    rc, out = lauf(SRC)
    if rc != 0:
        print(out[-2000:])
        print("ABBRUCH: Der unverfälschte Lauf ist schon rot — dann misst "
              "keine Mutation etwas.")
        return 2
    print("  ok    grün (rc=0)")

    gut = schlecht = 0
    for name, datei, alt, neu, punkt in MUTATIONEN:
        td = Path(tempfile.mkdtemp(prefix="gegenprobe-wb-"))
        baum = td / "src"
        kopiere(baum)
        ziel = baum / datei
        text = ziel.read_text(encoding="utf-8")
        if alt not in text:
            print(f"  FAIL  {name}: Muster steht nicht in {datei} — "
                  "Mutation wirkt nicht")
            schlecht += 1
            shutil.rmtree(td, ignore_errors=True)
            continue
        ziel.write_text(text.replace(alt, neu, 1), encoding="utf-8")
        rc, out = lauf(baum)
        getroffen = re.search(r"FAIL\s+" + re.escape(punkt), out) is not None
        if rc != 0 and getroffen:
            print(f"  ok    {name} → rot an „{punkt}“")
            gut += 1
        else:
            print(f"  FAIL  {name}: nicht rot an „{punkt}“ (rc={rc})")
            for z in out.splitlines():
                if "FAIL" in z:
                    print("        " + z.strip())
            schlecht += 1
        shutil.rmtree(td, ignore_errors=True)

    print()
    print(f"Gegenprobe: {gut}/{len(MUTATIONEN)} rot, {schlecht} grün geblieben")
    return 0 if schlecht == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
