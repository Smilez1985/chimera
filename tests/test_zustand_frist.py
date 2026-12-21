"""Zustands-Frist: ein hängender Zustand fällt nach der Frist auf `wartet` zurück.

Auftrag smilez (Noisy-Recon, 21.12.2026): „Ein hängender Zustand hat keine
Frist." `loopguard` erkennt Werkzeug-Rekursion, aber nicht einen Zustand,
der stehen bleibt. Geprüft wird:
  * die reine Stufe `zustand_stufe` (die Uhr ist ein Parameter, kein sleep),
  * die App-Methode `zustand_takt` mit einem Doppel (meldet `wartet` nach
    der Frist, davor nicht),
  * dass `Agent._state` den Fortschritt fortschreibt.

Aufruf: python3 tests/test_zustand_frist.py
Gegenprobe: python3 tests/gegenprobe_zustand_frist.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.loop import Agent  # noqa: E402
from chimera.app import ZUSTAND_FRIST_S, Chimera, zustand_stufe  # noqa: E402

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


print("== zustand_stufe (rein) ==")
check("kein Zustand: nichts", zustand_stufe(None, 0.0, 9999.0), None)
check("wartet: nichts", zustand_stufe("wartet", 0.0, 9999.0), None)
check("ohne Fortschritt: nichts", zustand_stufe("arbeitet", None, 9999.0), None)
check("frisch: nichts", zustand_stufe("arbeitet", 1000.0, 1000.0 + 1.0), None)
check("genau an der Frist: nichts",
      zustand_stufe("arbeitet", 0.0, ZUSTAND_FRIST_S), None)
check("einen Schritt über der Frist: wartet",
      zustand_stufe("werkzeug", 0.0, ZUSTAND_FRIST_S + 0.1), "wartet")
check("auch denkt fällt zurück", zustand_stufe("denkt", 10.0, 10.0 + ZUSTAND_FRIST_S + 1), "wartet")
check("spricht ebenso", zustand_stufe("spricht", 10.0, 10.0 + ZUSTAND_FRIST_S + 1), "wartet")
check("Frist ist positiv und endlich", 0 < ZUSTAND_FRIST_S < 3600, True)

print("== Chi.zustand_takt (mit Doppel) ==")


class FakeChi:
    def __init__(self, zustand="arbeitet", fortschritt=1000.0):
        self.face = SimpleNamespace(_zustand=zustand)
        self.session = SimpleNamespace(agent=SimpleNamespace(_fortschritt=fortschritt))
        self.gemeldet = []

    def _on_state(self, what):
        self.gemeldet.append(what)
        # wie das echte Gesicht: "wartet" nimmt den Zustand zurück
        self.face._zustand = None if what == "wartet" else what


takt = Chimera.zustand_takt

f = FakeChi("arbeitet", 1000.0)
check("vor der Frist: nichts gemeldet", takt(f, 1000.0 + 100), None)
check("vor der Frist: Liste leer", f.gemeldet, [])
check("nach der Frist: wartet", takt(f, 1000.0 + ZUSTAND_FRIST_S + 1), "wartet")
check("nach der Frist: gemeldet", f.gemeldet, ["wartet"])
check("zweiter Takt: nichts mehr zu tun", takt(f, 1000.0 + ZUSTAND_FRIST_S + 99), None)
check("zweiter Takt: nur einmal gemeldet", f.gemeldet, ["wartet"])

f2 = FakeChi(None, 1000.0)
check("kein Zustand im Gesicht: nichts", takt(f2, 9999.0), None)

f3 = FakeChi("wartet", 1000.0)
check("schon wartet: nichts", takt(f3, 9999.0), None)

f4 = FakeChi("denkt", None)
check("ohne Zeitstempel (nie gemeldet): nichts", takt(f4, 9999.0), None)

print("== Agent._state schreibt den Fortschritt fort ==")
import time as _time  # noqa: E402

# Minimaler Agent ohne Registry/Toolbox: nur die Felder, die _state braucht.
a = Agent.__new__(Agent)
a.on_state = None
a._fortschritt = None
a._state("denkt")
erst = a._fortschritt
ok("_state setzt den Fortschritt") if isinstance(erst, float) and erst > 0 else bad(
    f"kein Fortschritt gesetzt: {erst!r}")
a._fortschritt = 1.0
a._state("wartet")
ok("jeder Zustandswechsel zählt") if a._fortschritt and a._fortschritt > 1.0 else bad(
    f"nicht fortgeschrieben: {a._fortschritt!r}")
_ = _time  # benutzt, damit der Import nicht als ungenutzt auffällt

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
