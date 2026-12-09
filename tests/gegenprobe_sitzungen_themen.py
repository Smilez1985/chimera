"""Gegenprobe zu tests/test_sitzungen_themen.py (DESIGN Regel 9).

Jede Mutation verfaelscht eine Zusage der Regel „Sitzungen sind Themen";
der Test muss rot werden. Danach wird die Datei Byte fuer Byte
zurueckgelegt und mit `cmp` geprueft.

Aufruf: python3 tests/gegenprobe_sitzungen_themen.py
Ergebnis: "0 gruen" ist gut.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ABLAGE = ROOT / "src" / "chimera" / "ablage.py"

MUTATIONEN = [
    # Ein gesetzter Titel wird ueberschrieben -- dann benennt die Suche
    # Treffer mit dem falschen Thema.
    ("titel-ueberschreibbar",
     ABLAGE,
     '        if str(vorhanden.get("titel") or "").strip():\n            return',
     '        if False:\n            return'),
    # Archivieren raeumt den Zeiger nicht -- dann zeigt `haupt` auf eine
    # Sitzung, die nicht mehr in sitzungen/ liegt.
    ("zeiger-zeigt-ins-archiv",
     ABLAGE,
     "                    if z.read_text(encoding=\"utf-8\").strip() == sid:\n                        z.unlink()",
     "                    if False:\n                        z.unlink()"),
    # Die Suche durchsucht nur die aktive Sitzung.
    ("nur-aktive-sitzung",
     ABLAGE,
     "        # 2. entpackte Archive\n        for d in sorted(",
     "        # 2. entpackte Archive\n        for d in ():  # for d in sorted("),
    # Gepackte Archive werden nicht gelesen.
    ("tgz-ungelesen",
     ABLAGE,
     "        for p in sorted((self.wurzel / \"archiv\").glob(\"*.tgz\")):",
     "        for p in []:"),
    # Ohne Grenze: die Archivpolitik packt nie.
    ("archiv-waechst-entpackt",
     ABLAGE,
     "        for alt in dirs[ARCHIV_ENTPACKT:]:",
     "        for alt in []:"),
]


def main() -> int:
    print("=== Gegenprobe: Sitzungen sind Themen ===")
    gruen = 0
    gesamt = 0
    for name, datei, alt, neu in MUTATIONEN:
        gesamt += 1
        text = datei.read_text(encoding="utf-8")
        n = text.count(alt)
        if n != 1:
            print(f"  FEHLT  {name}: Muster {n}x statt 1x")
            gruen += 1
            continue
        datei.write_text(text.replace(alt, neu, 1), encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, str(ROOT / "tests" / "test_sitzungen_themen.py")],
                               capture_output=True, text=True, timeout=180,
                               env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin:/usr/local/bin"})
        finally:
            datei.write_text(text, encoding="utf-8")
        if datei.read_text(encoding="utf-8") != text:
            print(f"  FEHLER {name}: Datei nicht zurueckgelegt!")
            gruen += 1
            continue
        if p.returncode == 0:
            print(f"  GRUEN (schlecht): {name}")
            gruen += 1
        else:
            print(f"  rot (gut): {name}")
    print(f"== {gruen} gruen ==")
    return 0 if gruen == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
