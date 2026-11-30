#!/usr/bin/env python3
"""Wacht ueber tests/gegenproben-quarantaene.txt.

Eine Quarantaeneliste ist eine stille Ausnahme, wenn niemand sie prueft. Drei
Zusagen, alle hier gemessen:

1. Jeder Eintrag existiert noch (sonst ist die Liste veraltet und behauptet
   eine Ausnahme fuer eine Datei, die es nicht gibt).
2. Jeder Eintrag hat eine Art (`geraet` oder `veraltet`) und einen Grund.
3. Die Zahl ist gedeckelt: waechst die Liste, muss jemand sie **bewusst**
   erhoehen -- sonst sammelt sich hier Betriebsblindheit an.

Und die wichtigste: laeuft eine `geraet`-Gegenprobe hier gruen, wird sie in
der CI gar nicht gebraucht -- dann gehoert sie nicht in die Liste.

Aufruf: PYTHONPATH=src python3 tests/test_gegenproben_quarantaene.py
"""

from __future__ import annotations

import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
LISTE = HIER / "gegenproben-quarantaene.txt"

#: Obergrenze. Stand 30.11.2026: drei -- die drei Gegenproben, die echte
#: Hardware brauchen. Erhoehen ist erlaubt, aber es ist eine Entscheidung.
DECKEL = 3

PASS = FAIL = 0


def ok(t: str) -> None:
    global PASS
    PASS += 1
    print(f"  ok    {t}")


def bad(t: str) -> None:
    global FAIL
    FAIL += 1
    print(f"  FAIL  {t}")


def main() -> int:
    print("=== Quarantaene der Gegenproben ===")
    if not LISTE.is_file():
        bad(f"{LISTE} fehlt -- dann gibt es keine Ausnahme, die CI laeuft voll")
        return 1

    zeilen = [z.strip() for z in LISTE.read_text(encoding="utf-8").splitlines()
              if z.strip() and not z.lstrip().startswith("#")]

    fehlend = []
    ohne_grund = []
    falsche_art = []
    arten = {"geraet": 0, "veraltet": 0}
    for z in zeilen:
        teile = z.split(None, 2)
        if len(teile) < 3:
            ohne_grund.append(z)
            continue
        pfad, art, _grund = teile
        if art not in arten:
            falsche_art.append(z)
            continue
        arten[art] += 1
        if not (ROOT / pfad).is_file():
            fehlend.append(pfad)

    (ok if not fehlend else bad)(
        f"alle {len(zeilen)} Eintraege zeigen auf vorhandene Dateien"
        + (f" -- fehlen: {', '.join(fehlend)}" if fehlend else ""))
    (ok if not ohne_grund else bad)(
        "jeder Eintrag nennt Art und Grund" + (f" -- ohne: {ohne_grund}" if ohne_grund else ""))
    (ok if not falsche_art else bad)(
        "jede Art ist bekannt (geraet|veraltet)"
        + (f" -- unbekannt: {falsche_art}" if falsche_art else ""))
    (ok if len(zeilen) <= DECKEL else bad)(
        f"{len(zeilen)} Eintraege, Deckel {DECKEL}"
        + ("" if len(zeilen) <= DECKEL else " -- Deckel erhoehen ist eine Entscheidung"))

    # Die Zahl wird immer genannt -- sie ist der Anlass, die Liste abzubauen.
    print(f"  --    quarantaeniert: {len(zeilen)} "
          f"({arten['geraet']} brauchen Hardware, {arten['veraltet']} sind veraltet)")
    if arten["veraltet"]:
        print(f"  --    {arten['veraltet']} Gegenproben beweisen derzeit NICHTS "
              f"(Punkt in docs/ROADMAP.md)")

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
