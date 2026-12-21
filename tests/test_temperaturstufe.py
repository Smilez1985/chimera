"""Temperaturkopplung der Zeichenlast (21.12.2026, Roadmap Phase 3).

Am Pi Zero 2 W gemessen (21.12.): Leerlauf 39,2 °C; vier Busy-Schleifen
fuehren nach ~2,5 min auf 60 °C, nach ~4,7 min auf 68,8 °C (Frequenz noch
1 GHz); Firmware drosselt ab `temp_limit=75`. Daraus die Stufen:
ok (<60), warn (60–70), critical (ab 70).

Geprueft: die reine Stufe `temperatur_stufe`, die Bildabstands-Bremse
`temperatur_bremse` und dass `_show_intern` bei critical das Gesicht NICHT
neu zeichnet (nur die Statuszeile wechselt).

Aufruf: python3 tests/test_temperaturstufe.py
Gegenprobe: python3 tests/gegenprobe_temperaturstufe.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.display.panel import NullPanel  # noqa: E402
from chimera.render.avatar import (  # noqa: E402
    TEMP_CRIT_C, TEMP_CRIT_S, TEMP_WARN_C, TEMP_WARN_S,
    NoisyRenderer, State, temperatur_bremse, temperatur_stufe)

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


print("== temperatur_stufe ==")
check("Leerlauf 39 °C: ok", temperatur_stufe(39.0), "ok")
check("knapp unter warn: ok", temperatur_stufe(TEMP_WARN_C - 0.1), "ok")
check("genau an warn: warn", temperatur_stufe(TEMP_WARN_C), "warn")
check("mittendrin (65 °C): warn", temperatur_stufe(65.0), "warn")
check("knapp unter critical: warn", temperatur_stufe(TEMP_CRIT_C - 0.1), "warn")
check("genau an critical: critical", temperatur_stufe(TEMP_CRIT_C), "critical")
check("68,8 °C (4,7 min Last, gemessen): warn", temperatur_stufe(68.8), "warn")
check("75 °C (temp_limit): critical", temperatur_stufe(75.0), "critical")
check("Schwellen in der richtigen Ordnung", 0 < TEMP_WARN_C < TEMP_CRIT_C, True)
check("warn unter temp_limit=75", TEMP_WARN_C < 75 and TEMP_CRIT_C <= 75, True)

print("== temperatur_bremse ==")
check("ok: Bildabstand bleibt", temperatur_bremse(0.066, "ok"), 0.066)
check("warn: gedeckelt auf 0.25 s", temperatur_bremse(0.066, "warn"), TEMP_WARN_S)
check("warn: schneller Wunsch bleibt gedeckelt", temperatur_bremse(0.05, "warn"), TEMP_WARN_S)
check("warn: langsamerer Wunsch bleibt", temperatur_bremse(0.5, "warn"), 0.5)
check("critical: gedeckelt auf 1 s", temperatur_bremse(0.066, "critical"), TEMP_CRIT_S)
check("critical: langsamerer Wunsch bleibt", temperatur_bremse(2.0, "critical"), 2.0)

print("== _show_intern: critical zeichnet kein neues Gesicht ==")
r = NoisyRenderer(State(), NullPanel(), thermal_path="")
_orig = r.render
rufe = [0]


def _gezaehlt():
    rufe[0] += 1
    return _orig()


r.render = _gezaehlt
r.cpu_temp = 45.0
r.show()
check("ok: ein Gesicht gezeichnet", rufe[0], 1)
check("letztes Gesicht gemerkt", r._letztes_gesicht is not None, True)

r.cpu_temp = 72.0
r.show()
check("critical: KEIN neues Gesicht", rufe[0], 1)
check("critical: letztes Gesicht bleibt stehen", r._letztes_gesicht is not None, True)

r.cpu_temp = 63.0
r.show()
check("warn: Gesicht wird weiter gezeichnet", rufe[0], 2)

r.cpu_temp = 71.0
r.show()
r.show()
check("critical zweimal hintereinander: kein render", rufe[0], 2)

r.cpu_temp = 50.0
r.show()
check("wieder ok: render laeuft wieder", rufe[0], 3)

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
