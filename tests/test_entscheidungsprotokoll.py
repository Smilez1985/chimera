"""Entscheidungsprotokoll nur bei Wechsel (Signatur, 21.12.2026).

Auftrag smilez (Noisy-Recon): eine Zeile je Wechsel, nicht je Takt. Noisy
schrieb 11 241 Zeilen in 4,5 h, wenn es bei jedem Durchgang loggte; mit der
Signatur (Zustand, Mood, Quelle) bleibt es eine Zeile je Wechsel.

Geprueft: die reine `signatur()` und `Face._protokoll` ueber echte Aufrufe
(`show_state`, `set_by_name`) mit einem Log-Mitleser.

Aufruf: python3 tests/test_entscheidungsprotokoll.py
Gegenprobe: python3 tests/gegenprobe_entscheidungsprotokoll.py
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.face import Face, signatur  # noqa: E402
from chimera.render.avatar import State  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def check(m, got, want):
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")


print("== signatur (rein) ==")
check("wartet, ohne Ausdruck", signatur(None, None, "zustand"), "wartet|-|zustand")
check("Zustand und Ausdruck", signatur("denkt", "THINKING", "zustand"),
      "denkt|THINKING|zustand")
check("Quelle zaehlt mit", signatur("arbeitet", "WORK", "agent") !=
      signatur("arbeitet", "WORK", "zustand"), True)
check("ohne Quelle: Gedankenstrich", signatur("wartet", "IDLE"), "wartet|IDLE|-")

BIB = ROOT / "data" / "moods-builtin.json"


class Mitleser(logging.Handler):
    """Sammelt die Protokollzeilen des Gesicht-Moduls auf INFO."""

    def __init__(self):
        super().__init__(level=logging.INFO)
        self.zeilen: list[str] = []

    def emit(self, record):
        msg = record.getMessage()
        if msg.startswith("Gesicht: Entscheidung "):
            self.zeilen.append(msg[len("Gesicht: Entscheidung "):])


def neues_face():
    reg = Registry.load(BIB)
    st = State()
    return Face(reg, st), st


print("== eine Zeile je Wechsel, keine je Aufruf ==")
leser = Mitleser()
log = logging.getLogger("chimera.agent.face")
log.addHandler(leser)
alt_level = log.level
log.setLevel(logging.INFO)
try:
    face, st = neues_face()
    face.show_state("wartet")
    n0 = len(leser.zeilen)
    check("frisch: wartet -> eine Zeile", n0, 1)
    check("Zeile nennt wartet und zustand", leser.zeilen[-1].split("|")[0], "wartet")

    face.show_state("wartet")
    check("gleiche Signatur: keine neue Zeile", len(leser.zeilen), n0)

    face.show_state("denkt")
    n1 = len(leser.zeilen)
    check("Wechsel auf denkt: eine Zeile", n1, n0 + 1)
    check("Zeile nennt denkt", leser.zeilen[-1].split("|")[0], "denkt")

    face.show_state("denkt")
    face.show_state("denkt")
    check("denkt wiederholt: keine neue Zeile", len(leser.zeilen), n1)

    face.set_by_name("ROCK")
    n2 = len(leser.zeilen)
    check("set_by_name: eine Zeile", n2, n1 + 1)
    check("Quelle agent in der Zeile", leser.zeilen[-1].split("|")[-1], "agent")
    check("Ausdruck ROCK in der Zeile", leser.zeilen[-1].split("|")[1], "ROCK")

    face.show_state("wartet")
    n3 = len(leser.zeilen)
    check("zurueck auf wartet: eine Zeile", n3 > n2, True)
    check("Zeile nennt wartet", leser.zeilen[-1].split("|")[0], "wartet")
    face.show_state("wartet")
    check("wartet wiederholt: keine neue Zeile", len(leser.zeilen), n3)

    # Viele Takte mit demselben Zustand duerfen nicht wachsen.
    vorher = len(leser.zeilen)
    for _ in range(100):
        face.show_state("wartet")
    check("100 Takte ohne Wechsel: 0 neue Zeilen", len(leser.zeilen), vorher)
finally:
    log.removeHandler(leser)
    log.setLevel(alt_level)

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
