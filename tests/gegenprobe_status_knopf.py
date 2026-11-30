"""Gegenprobe zu tests/js/status_knopf.mjs.

Ohne sie wäre "der Knopf entsteht und schickt den richtigen Namen" eine
Behauptung: der Test könnte auch dann grün sein, wenn die Bedingung nie
zutrifft (genau der Fehler vom 29.11.) oder der Knopf den falschen Dienst
schickt.

Aufruf: python3 tests/gegenprobe_status_knopf.py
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
JS = ROOT / "rust/crates/gateway/web/module/status/status.js"
NODE_TEST = HIER / "js" / "status_knopf.mjs"

MUTATIONEN = [
    # 1. Der alte Fehler: Vergleich gegen die Grossschreibung.
    ("gruppe-grossgeschrieben",
     'String(z.gruppe || "").toLowerCase() === "dienste"',
     'String(z.gruppe || "") === "DIENSTE"',
     "Knopf bei chimera"),
    # 2. Knopf bei jeder Zeile -- auch Laufzeit und Tailnet.
    ("knopf-ueberall",
     'String(z.gruppe || "").toLowerCase() === "dienste" && KNOPF.includes(z.titel)',
     'true',
     "kein Knopf bei Laufzeit"),
    # 3. Falscher Name im Rumpf.
    ("falscher-name",
     'body: JSON.stringify({ dienst: z.titel })',
     'body: JSON.stringify({ dienst: "chimera" })',
     "Klick sendet den Dienstnamen"),
    # 4. Die Knopf-Liste ist die Zusage "welche Dienste haben einen Knopf" --
    #    sie muss zur Route passen. Ein fehlender Eintrag faellt auf.
    ("dienst-fehlt-in-der-liste",
     'const KNOPF = ["chimera", "chimera-gateway", "chimera-runner", "chimera-sohelper"];',
     'const KNOPF = ["chimera", "chimera-runner", "chimera-sohelper"];',
     "Knopf bei chimera-gateway"),
]


def lauf(js: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_STATUS_JS=str(js))
    r = subprocess.run(["node", str(NODE_TEST)], capture_output=True, text=True,
                       timeout=120, env=env)
    return r.returncode, r.stdout + r.stderr


def main() -> int:
    if not shutil.which("node"):
        print("uebersprungen: node nicht vorhanden")
        return 0
    print("== Grundlauf (unverfaelscht) muss gruen sein")
    rc, out = lauf(JS)
    if rc != 0:
        print(out[-1200:])
        print("ABBRUCH: der unveraenderte Lauf ist schon rot")
        return 2
    print("  ok    gruen (rc=0)")

    gut = schlecht = 0
    for name, alt, neu, punkt in MUTATIONEN:
        td = Path(tempfile.mkdtemp(prefix="gp-status-", dir="/var/tmp"))
        ziel = td / "status.js"
        text = JS.read_text(encoding="utf-8")
        if alt not in text:
            print(f"  FAIL  {name}: Muster steht nicht in status.js")
            schlecht += 1
            shutil.rmtree(td, ignore_errors=True)
            continue
        ziel.write_text(text.replace(alt, neu, 1), encoding="utf-8")
        rc, out = lauf(ziel)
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
