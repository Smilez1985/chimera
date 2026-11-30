"""Gegenprobe zu `tests/test_wahl_modul_js.py`.

Jede Zusage in einer Kopie von `wahl.js` verfälschen; der JS-Test muss an der
erwarteten Stelle rot werden. Ohne das wäre „die Kette wird als ganze Liste
gesendet" eine Behauptung: der Test könnte auch dann grün sein, wenn das
Modul die Liste im Test selbst zusammenbaut.

Aufruf: python3 tests/gegenprobe_wahl_module.py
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
JS = ROOT / "rust/crates/gateway/web/module/wahl/wahl.js"
NODE_TEST = HIER / "js" / "wahl_module.mjs"

MUTATIONEN = [
    # 1. Kandidaten ohne Filter: der schon gewählte Eintrag stünde doppelt da
    #    (und das Gateway lehnt die ganze Liste ab).
    ("gewaehltes-nicht-gefiltert",
     '        if (!vorhanden.has(v)) kandidaten.push(v);',
     '        kandidaten.push(v);',
     "schon gewählter fehlt in den Kandidaten"),
    # 2. Nur der neue Eintrag wird geschickt statt der ganzen Kette.
    ("nur-zusatz-gesendet",
     '      const liste = [...(this.ketteListe || []), auswahl.value];',
     '      const liste = [auswahl.value];',
     "bestehender Eintrag bleibt erhalten"),
    # 3. Suchquellen gehen nicht als Liste raus, sondern als Text.
    ("quellen-als-text",
     '    const a = await this.post("/api/wahl/suche", { quellen });',
     '    const a = await this.post("/api/wahl/suche", { quellen: String(quellen) });',
     "beide Quellen im Rumpf"),
    # 4. Ausgeschaltete Anbieter werden mitgenommen.
    ("aus-ignoriert",
     '      if (a.an === false) continue;\n',
     '',
     "abgeschalteter Anbieter kommt nicht vor"),
]


def lauf(js: Path) -> tuple[int, str]:
    env = dict(os.environ, CHIMERA_WAHL_JS=str(js))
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
        td = Path(tempfile.mkdtemp(prefix="gp-wahl-", dir="/var/tmp"))
        ziel = td / "wahl.js"
        text = JS.read_text(encoding="utf-8")
        if alt not in text:
            print(f"  FAIL  {name}: Muster steht nicht in wahl.js")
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
