#!/usr/bin/env python3
"""Selbsttest fuer tools/testauswahl.py.

Ein Auswahlwerkzeug ist gefaehrlich, wenn es **zu wenig** auswaehlt: dann ist
die CI gruen und niemand hat gemessen. Deshalb wird hier nicht die Formel
geprueft, sondern das Verhalten an der echten Karte des Baums:

* eine Aenderung an einem Modul zieht die Tests mit, die es importieren
  -- auch indirekt (Test -> loop -> tools);
* eine Aenderung an einer Installer-Bibliothek zieht die Tests mit, die sie
  laden (`$HERE/lib/…`);
* eine Datei, die kein Test nennt, zieht **nichts** (sonst waere die Auswahl
  wertlos) -- ausser die Tests ohne Zuordnung, die immer laufen;
* eine geloeschte Datei wird nicht zum Fehler.

Aufruf: PYTHONPATH=src python3 tests/test_testauswahl.py
Gegenprobe: python3 tests/gegenprobe_testauswahl.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
TOOL = Path(os.environ.get("CHIMERA_TESTAUSWAHL_TOOL")
            or ROOT / "tools" / "testauswahl.py")

PASS = FAIL = 0


def ok(text: str) -> None:
    global PASS
    PASS += 1
    print(f"  ok    {text}")


def bad(text: str) -> None:
    global FAIL
    FAIL += 1
    print(f"  FAIL  {text}")


def check(name: str, ist, soll) -> None:
    if ist == soll:
        ok(name)
    else:
        bad(f"{name} — erwartet {soll!r}, bekam {ist!r}")


def hat(name: str, menge, teil) -> None:
    (ok if teil in menge else bad)(f"{name} ({teil})")


def hatnicht(name: str, menge, teil) -> None:
    if teil in menge:
        bad(f"{name} — {teil} unerwartet dabei")
    else:
        ok(name)


def waehle(*dateien: str) -> set[str]:
    p = subprocess.run([sys.executable, str(TOOL), "--geaendert", *dateien],
                       cwd=str(ROOT), capture_output=True, text=True)
    return {z for z in p.stdout.splitlines() if z.endswith((".py", ".sh"))}


def lade_tool():
    spec = importlib.util.spec_from_file_location("testauswahl", TOOL)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


print("== 1. Die Karte deckt den Baum ==")
t = lade_tool()
karte, tests = t.karte_bauen()
check("Testdateien gefunden", len(tests) > 100, True)
ohne = [p for p, z in karte.items() if not z]
# Tests ohne Zuordnung sind erlaubt, aber sie muessen selten sein und immer
# laufen -- sonst waere die Auswahl ein Blindflug.
check("hoechstens 5 % ohne Zuordnung", len(ohne) * 20 <= len(karte), True)

print("\n== 2. Import zieht mit (auch indirekt) ==")
# tools.py wird von loop.py importiert; Tests, die loop importieren, muessen
# bei einer Aenderung an tools.py mitlaufen.
gewaehlt = waehle("src/chimera/agent/tools.py")
hat("Aenderung an agent/tools.py zieht den Agenten-Test", gewaehlt,
    "tests/test_agent.py")
hatnicht("er zieht nicht den Installer-Test", gewaehlt,
         "installer/tests/test-gateway.sh")

print("\n== 3. Installer-Bibliothek zieht die Tests, die sie laden ==")
gewaehlt = waehle("installer/lib/common.sh")
hat("Aenderung an lib/common.sh zieht einen Test, der sie laedt", gewaehlt,
    "installer/tests/test-detect-board.sh")

print("\n== 4. Fremde Datei zieht nichts ==")
# Eine Datei, die kein Test anfasst: die README. Sie darf keine Testflut
# ausloesen -- sonst spart die Auswahl nichts. Die Tests OHNE Zuordnung
# laufen immer und sind deshalb erlaubt; verglichen wird ohne sie.
ohne_pfade = {str(p.relative_to(ROOT)) for p in ohne}
gewaehlt = waehle("README.md")
ueberzaehlig = {g for g in gewaehlt if g not in ohne_pfade}
check("README zieht nur die immer laufenden Tests", ueberzaehlig, set())
check("die immer laufenden sind es genau", gewaehlt, ohne_pfade)

print("\n== 4b. Eine geänderte Testdatei zieht sich selbst ==")
# GEMESSEN 30.11.: eine reparierte Gegenprobe wurde NICHT ausgewaehlt (0 von
# 198) -- die Auswahl kannte nur die Ziele des Tests, nicht ihn selbst. Wer
# einen Test aendert, will ihn laufen sehen.
gewaehlt = waehle("tests/gegenprobe_statuszeile.py")
hat("geaenderte Gegenprobe waehlt sich selbst", gewaehlt,
    "tests/gegenprobe_statuszeile.py")
gewaehlt = waehle("tests/test_agent.py")
hat("geaenderter Test waehlt sich selbst", gewaehlt, "tests/test_agent.py")

print("\n== 5. Gelöschte Datei ist kein Fehler ==")
p = subprocess.run([sys.executable, str(TOOL), "--geaendert",
                    "src/chimera/gibtsnicht.py"], cwd=str(ROOT),
                   capture_output=True, text=True)
check("rc 0 trotz fehlender Datei", p.returncode, 0)

print("\n== 6. --alles gibt alle ==")
p = subprocess.run([sys.executable, str(TOOL), "--geaendert", "--alles"],
                   cwd=str(ROOT), capture_output=True, text=True)
anzahl = len([z for z in p.stdout.splitlines() if z.endswith((".py", ".sh"))])
check("--alles liefert alle Testdateien", anzahl, len(tests))

print("\n== 7. Ohne Eingabe: Aufruffehler, keine stille Leere ==")
p = subprocess.run([sys.executable, str(TOOL), "--geaendert"], cwd=str(ROOT),
                   capture_output=True, text=True)
check("rc 2 ohne Aenderungsliste", p.returncode, 2)

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
