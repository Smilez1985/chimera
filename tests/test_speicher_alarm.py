"""Speicher-Warnung: LED rot und Warnton — beim Übergang, nicht im Dauerbetrieb.

Die Warnung selbst (`speicher_stufe`) prueft `test_speicherwacht.py`. Hier geht
es um die Anzeige: DESIGN, Regel „Speicherwacht" sagt „Warnton, LED rot".

Geprueft wird am echten Code (`Chimera._speicher_alarm`), aber ohne Dienst:
das Objekt wird ohne `__init__` gebaut, die LED ist eine Attrappe, die
aufzeichnet. Der Ton wird ersetzt, weil `aplay` auf dem Pruefstand fehlt —
gemessen wird, DASS gespielt werden sollte, nicht der Klang.

Aufruf: python3 tests/test_speicher_alarm.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera import freigabe_erinnerung as fe  # noqa: E402
from chimera.app import Chimera  # noqa: E402
from chimera.display import led as ledmod  # noqa: E402

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def pruefe(ist, soll, was):
    ok(was) if ist == soll else bad(f"{was} — erwartet {soll!r}, bekam {ist!r}")


class FakeLed:
    """Zeichnet auf, was der Dienst auf die LED legen will."""

    def __init__(self):
        self.rufe = []

    def melden(self, quelle, **kw):
        self.rufe.append((quelle, kw))
        return True


class Stub(Chimera):
    """Chimera ohne Dienst: nur das, was `_speicher_alarm` anfasst."""

    def __init__(self, led):
        self.led = led  # kein __init__, sonst startet der halbe Dienst


def alarm():
    led = FakeLed()
    s = Stub(led)
    gespielt = []
    echt_bauen, echt_spielen = fe.ton_bauen, fe.abspielen

    def bauen(pfad, **_kw):
        Path(pfad).write_bytes(b"RIFF")   # Attrappe, es wird nichts abgespielt
        return Path(pfad)

    def spielen(pfad, **_kw):
        gespielt.append(str(pfad))
        return ""                          # "" = gespielt, kein Fehler

    fe.ton_bauen, fe.abspielen = bauen, spielen
    try:
        s._speicher_alarm()
        for _ in range(50):
            if gespielt:
                break
            time.sleep(0.02)
        time.sleep(0.1)                    # drei Toene abwarten
    finally:
        fe.ton_bauen, fe.abspielen = echt_bauen, echt_spielen
    return led, gespielt


print("== LED: der Zustand 'speicher' ist rot und pulsierend ==")
pruefe(ledmod.DARSTELLUNG.get("speicher"), ((255, 0, 0), "puls"),
       "LED-Zustand 'speicher' ist rot und pulsierend")
if "speicher" in ledmod.QUELLEN:
    ok(f"Quelle 'speicher' im Katalog (Rang {ledmod.QUELLEN['speicher']})")
else:
    bad("Quelle 'speicher' fehlt im Katalog")

print("\n== Die Warnung legt LED und Ton auf ==")
led, gespielt = alarm()
pruefe(len(led.rufe), 1, "genau eine LED-Meldung (kein Dauerfeuer)")
if led.rufe:
    quelle, kw = led.rufe[0]
    pruefe(quelle, "speicher", "die Meldung laeuft ueber die Quelle 'speicher'")
    pruefe(kw.get("farbe"), (255, 0, 0), "Farbe ist rot")
    pruefe(kw.get("muster"), "puls", "Muster ist pulsierend")
    if kw.get("laufzeit_ms", 0) >= 10_000:
        ok(f"Laufzeit lang genug ({kw['laufzeit_ms'] // 1000} s)")
    else:
        bad(f"Laufzeit zu kurz: {kw.get('laufzeit_ms')}")
if gespielt:
    ok(f"Warnton gespielt ({len(gespielt)}x)")
else:
    bad("kein Warnton gespielt")

print("\n== Ohne aplay bleibt die Warnung stehen, statt zu scheitern ==")
led2 = FakeLed()
s2 = Stub(led2)
echt = fe.abspielen
fe.abspielen = lambda *_a, **_k: "aplay fehlt (Paket alsa-utils)"
try:
    s2._speicher_alarm()          # darf nicht werfen
    ok("fehlender Ton wirft nicht")
finally:
    fe.abspielen = echt
pruefe(len(led2.rufe), 1, "LED wurde trotzdem gesetzt")

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(0 if FAIL == 0 else 1)
