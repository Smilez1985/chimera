#!/usr/bin/env python3
"""Wacht dafuer, dass eine Gegenprobe ein UEBERSPRINGEN nicht fuer Gruen haelt.

Der Fall ist in der CI am 30.11. passiert: `test_pytest_sammler.py` sagt ohne
pytest "uebersprungen" und endet mit 0. Seine Gegenprobe fuehrt dann jede
Verfaelschung aus, sieht rc 0 und meldet "blieb gruen" -- sie misst nichts und
gibt vor, gemessen zu haben.

Die Regel, die der Test mechanisch prueft: **eine Gegenprobe, deren Test
ueberspringen kann, muss das Ueberspringen erkennen und abbrechen.** Erkennen
heisst: die Zeichenkette "uebersprungen" kommt in der Gegenprobe vor.

Das ist eine Strukturpruefung, kein Beweis -- den liefert der Lauf mit den
Werkzeugen vorhanden (in der CI sind node und pytest installiert). Aber es
faengt den naechsten Fall, bevor er still wird.

Aufruf: PYTHONPATH=src python3 tests/test_gegenproben_melden_skip.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent

#: Testdateien, die bei fehlendem Werkzeug "uebersprungen" melden und mit 0
#: enden. Ein Eintrag hier ist kein Fehler -- aber jede Gegenprobe dazu muss
#: das Ueberspringen erkennen.
SKIP_TESTE = {
    "test_pytest_sammler.py",
    "test_wahl_modul_js.py",
    "test_telegram_modul_js.py",
    "test_status_knopf_js.py",
    "test_rahmen_anmeldung.py",
    "test_freigaben_anzeige.py",
    "test_einstellungen_seite_js.py",
    "test_displays.py",
    "test_prozess_beenden.py",
}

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
    print("=== Gegenproben erkennen ein Ueberspringen ===")
    gesamt = 0
    ohne = []
    for gp in sorted(HIER.glob("gegenprobe_*.py")):
        text = gp.read_text(encoding="utf-8", errors="replace")
        trifft = sorted(t for t in SKIP_TESTE
                        if re.search(r"\b%s\b" % re.escape(t), text))
        if not trifft:
            continue
        gesamt += 1
        if "uebersprungen" not in text:
            ohne.append((gp.name, trifft))

    if gesamt == 0:
        ok("keine Gegenprobe haengt an einem Test, der ueberspringen kann")
        print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
        return 0

    (ok if not ohne else bad)(
        f"{gesamt - len(ohne)} von {gesamt} erkennen das Ueberspringen")
    for name, teste in ohne:
        print(f"        {name} prueft {', '.join(teste)} -- erkennt "
              f"\"uebersprungen\" nicht (meldet dann faelschlich Gruen)")

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
