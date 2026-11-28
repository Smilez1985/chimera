"""Warnungen auf der Statuszeile: Speicher knapp und CPU heiss.

Befund 28.11.2026: `statusline.QUELLEN` kannte `hitze`, aber **kein** Codepfad
rief `melden('hitze', ...)`; `speicher` fehlte dort ganz — die LED warnte, die
Zeile schwieg. Die DESIGN-Regel sagt: dieselben Namen, wo dieselbe Sache
gemeint ist.

Geprueft wird am echten Code: der Katalog (Rang, Stil, Abstandsregel) und der
Aufrufer (`Chimera._warnung_zeile`) mit einer echten `StatusLine` — ohne
Renderer, ohne Dienst.

Aufruf: python3 tests/test_statuszeile_warnung.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.app import Chimera  # noqa: E402
from chimera.display import led as ledmod  # noqa: E402
from chimera.display import statusline as sl  # noqa: E402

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
    def __init__(self):
        self.rufe = []

    def melden(self, quelle, **_kw):
        self.rufe.append(quelle)
        return True

    def zuruecknehmen(self, quelle):
        return True


class Stub(Chimera):
    """Chimera ohne Dienst: nur Statuszeile (und optional LED)."""

    def __init__(self, mit_led=False):
        self.statusline = sl.StatusLine(hoehe=40)
        self.led = FakeLed() if mit_led else None


print("== Katalog: dieselben Namen wie auf der LED ==")
for quelle in ("speicher", "hitze"):
    if quelle in sl.QUELLEN:
        ok(f"Quelle {quelle!r} ist bekannt (Rang {sl.QUELLEN[quelle]})")
    else:
        bad(f"Quelle {quelle!r} fehlt")

pruefe(sl.QUELLEN.get("speicher", 0) > sl.QUELLEN.get("hitze", 0), True,
       "Speicher knapp steht vor 'CPU heiss'")
stil = sl.STILE.get("speicher")
pruefe(stil is not None, True, "eigener Stil fuer 'speicher'")
if stil is not None:
    rot = stil.vordergrund
    pruefe(rot[0] > 200 and rot[1] < 160, True, f"Farbe ist rot ({rot})")
pruefe(sl.Arbiter.abstaende_pruefen(sl.QUELLEN), [], "Abstandsregel haelt")

print("\n== Aufruf: Uebergang setzt, Ende nimmt zurueck ==")
s = Stub()
pruefe(s.statusline.text(0), None, "ohne Warnung zeigt die Zeile keinen Warntext")
s._warnung_zeile("speicher", "Arbeitsspeicher knapp", True)
pruefe(s.statusline.text(0), "Arbeitsspeicher knapp", "nach dem Uebergang steht die Warnung")
pruefe(s.statusline.quelle(0), "speicher", "die Quelle heisst 'speicher'")
s._warnung_zeile("speicher", "", False)
pruefe(s.statusline.text(0), None, "nach dem Ende ist die Warnung weg")
pruefe(s.statusline.zuruecknehmen("speicher"), False, "zuruecknehmen ist idempotent")

print("\n== Laufzeit als Netz: die Warnung verfaellt von selbst ==")
s2 = Stub()
s2._warnung_zeile("speicher", "Arbeitsspeicher knapp", True)
# Dieselbe Uhr wie im Aufrufer: er rechnet mit time.monotonic().
basis = int(time.monotonic() * 1000)
pruefe(s2.statusline.text(basis + 299_000) is not None, True, "kurz vor Ablauf steht sie noch")
pruefe(s2.statusline.text(basis + 301_000), None, "nach 300 s ist sie von selbst weg")

print("\n== Ohne Statuszeile passiert nichts (kein Absturz) ==")


ohnes = Chimera.__new__(Chimera)
ohnes.statusline = None
ohnes.led = None
try:
    ohnes._warnung_zeile("speicher", "egal", True)
    ok("ohne Zeile kein Fehler")
except Exception as exc:                             # noqa: BLE001
    bad(f"ohne Zeile geworfen: {exc}")

print("\n== Dieselbe Quelle gibt es auch auf der LED ==")
s3 = Stub(mit_led=True)
s3._warnung_zeile("speicher", "Arbeitsspeicher knapp", True)
pruefe(s3.statusline.quelle(0), "speicher", "Zeile zeigt 'speicher'")
pruefe("speicher" in ledmod.QUELLEN, True, "LED kennt dieselbe Quelle")

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(0 if FAIL == 0 else 1)
