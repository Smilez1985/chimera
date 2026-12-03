#!/usr/bin/env python3
"""Gegenprobe zu test_displays.py (Regel 9): Je eine Zusage des Treiber-
pakets wird in einer KOPIE des Quellbaums verfaelscht; der Test laeuft gegen
die Kopie und muss rot werden -- und zwar am erwarteten Pruefpunkt.

Eine Mutation, die die Datei nicht veraendert (Muster fehlt), ist selbst ein
Fehler: sonst „faengt" der Test eine Mutation, die nie stattfand.

Aufruf: python3 tests/gegenprobe_displays.py   (braucht kein PYTHONPATH)
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEST = REPO / "tests" / "test_displays.py"
PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def lauf(src: Path) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(src), CHIMERA_SRC=str(src))
    env.pop("CHIMERA_ROOT", None)
    env.pop("CHIMERA_ANZEIGE", None)
    r = subprocess.run([sys.executable, str(TEST)], env=env, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def mutation(name: str, datei: str, alt: str, neu: str, erwartet: str) -> None:
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "src"
        shutil.copytree(REPO / "src", src)
        ziel = src / datei
        text = ziel.read_text(encoding="utf-8")
        if text.count(alt) != 1:
            bad(f"{name}: Muster {alt!r} {text.count(alt)}x in {datei} (erwartet genau 1)")
            return
        ziel.write_text(text.replace(alt, neu), encoding="utf-8")
        rc, aus = lauf(src)
        if rc == 0:
            bad(f"{name}: Test blieb gruen")
        elif f"FAIL  {erwartet}" in aus:
            ok(f"{name}: rot bei '{erwartet}'")
        else:
            bad(f"{name}: rot, aber nicht bei '{erwartet}'")
            for z in aus.splitlines():
                if "FAIL" in z:
                    print("        " + z.strip())


print("=== Gegenprobe Treiberpaket ===")
rc, aus = lauf(REPO / "src")
if rc == 0:
    ok("unveraendert gruen")
else:
    bad("unveraendert schon rot -- Gegenprobe nicht aussagekraeftig")
    print(aus[-800:])

# M1: „eingerichtet" waehlt doch (die Haltung vor smilez' Entscheidung).
mutation("eingerichtet-waehlt", "chimera/displays/erkennen.py",
         'elif klasse == "eindeutig" and treffer is True:',
         'elif klasse in ("eindeutig", "eingerichtet") and treffer is True:',
         "eingerichtet waehlt nicht")

# M2: Pflicht verletzt wird ignoriert -> falsche Kennung waehlt trotzdem.
mutation("pflicht-ignoriert", "chimera/displays/erkennen.py",
         "if pflicht_da and pflicht_ok is False:\n            continue",
         "if False:\n            continue",
         "falsche Kennung: Rueckfall")

# M3: Mehrdeutig wird geraten -- erster Kandidat gewinnt, obwohl CHIMERA_ANZEIGE
#     unbekannt ist.
mutation("einstellung-geraten", "chimera/displays/erkennen.py",
         "return Befund(None, f\"CHIMERA_ANZEIGE={einstellung!r} ist kein bekanntes Modul \"",
         "return Befund(next(iter(profile)), f\"CHIMERA_ANZEIGE={einstellung!r} ist kein bekanntes Modul \"",
         "unbekannte Einstellung waehlt nichts")

# M4: Der Grund verschwindet -- der Defekt sieht aus wie "keine Anzeige".
# ANKER KORRIGIERT am 04.12.2026: Die Mutation zeigte auf den NullPanel-Zweig
# der Fassade, der Test prueft aber den Hinweis des NACHHOLPANELS (seit dem
# Umbau vom 15.11. laeuft eine belegte Anzeige dort durch). Sie lief seither
# nie, weil sich displays/ nicht aenderte -- aufgefallen, als sie nach dem
# Property-Umbau zum ersten Mal wieder angeworfen wurde (47219535860).
mutation("fassade-ohne-grund", "chimera/displays/nachhol.py",
         '        self.hinweis = (f"Anzeige {typ} ({quelle}) war beim Start belegt: "\n'
         '                        f"{grund} — wird nachgeholt")',
         '        self.hinweis = ""',
         "defekte Anzeige: Grund steht da")

# M5: Die Fassade liest state/anzeige nicht mehr (nur noch die Umgebung).
mutation("fassade-ohne-state", "chimera/display/panel.py",
         'wert = pfad.read_text(encoding="utf-8").strip()',
         'wert = ""',
         "state/anzeige: Modul geoeffnet")

# M6: Ausdruecklich verlangtes Modul faellt still auf NullPanel zurueck.
mutation("fassade-schluckt-explizit", "chimera/display/panel.py",
         'if kind != "auto":\n            raise',
         'if False:\n            raise',
         "ausdruecklich verlangtes Modul: Fehler schlaegt durch")

# M7: Registry prueft nicht mehr, dass typ == Ordnername.
mutation("registry-ohne-typpruefung", "chimera/displays/registry.py",
         "if p.typ != o.name:",
         "if False:",
         "falscher typ: Modul uebersprungen")

# M8: numpy wieder beim Import geladen (Zustand vor dem 11.10.2026) -- jeder
# Installer-Aufruf zahlte dann 0,5 s am Pi Zero 2 W.
mutation("numpy-beim-import", "chimera/displays/base.py",
         "_np = None\n_np_versucht = False\n",
         "import numpy as _np\n_np_versucht = True\n",
         "Profil lesen laedt kein numpy")

# M9: Der schnelle Weg geht verloren -- Bilder werden immer bildpunktweise
# gewandelt. Die Ladezeit waere gewonnen, der Renderer 25-mal langsamer.
# "    np = _numpy()" steht DREIMAL (Bild, Abgleich, zeilenweise); mit der
# Zeile davor ist der erste Aufruf eindeutig (04.12.2026).
mutation("numpy-nie-geladen", "chimera/displays/base.py",
         '    rgb = image.convert("RGB")\n    np = _numpy()\n',
         '    rgb = image.convert("RGB")\n    np = None\n',
         "erstes Bild nutzt numpy")

print()
print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
