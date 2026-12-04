"""Ruhezeit vor einer Idle-Animation: Ablage, Werkzeug, Grenzen.

smilez, 25.11.2026: *„Ruhezeit vor filler durch User anpassbar, Standart 5 bis
15 min random"* und *„in den Avatar settings Tab (existiert bereits) im Web zu
und per Zuruf an den Agent auf allen Wegen"*.

Geprüft wird der **eine** Weg zur Ablage (`render/einstellungen.py`) und das
Werkzeug, über das der Agent es auf jedem Kanal setzt. Kein zweiter Speicher.

Aufruf: python3 tests/test_ruhezeit.py
Gegenprobe: python3 tests/gegenprobe_ruhezeit.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.face import Face  # noqa: E402
from chimera.agent.tools import Toolbox  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402
from chimera.render.avatar import State  # noqa: E402
from chimera.render.einstellungen import (  # noqa: E402
    FILLER_MAX_GRENZE, FILLER_MIN_GRENZE, STANDARD_FILLER_MAX,
    STANDARD_FILLER_MIN, Avatar, minuten_pruefen)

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
    if ist == soll:
        ok(f"{was}: {ist!r}")
    else:
        bad(f"{was}: {ist!r} (erwartet {soll!r})")


def reg():
    r = Registry()
    for m in json.loads((ROOT / "data" / "moods-builtin.json").read_text("utf-8"))["moods"]:
        r.add(m)
    return r


print("=== Grenzen der Ablage ===")
pruefe(minuten_pruefen(STANDARD_FILLER_MIN), STANDARD_FILLER_MIN, "5 ist gültig")
pruefe(minuten_pruefen(FILLER_MIN_GRENZE), FILLER_MIN_GRENZE, "Untergrenze gültig")
pruefe(minuten_pruefen(FILLER_MAX_GRENZE), FILLER_MAX_GRENZE, "Obergrenze gültig")
pruefe(minuten_pruefen(FILLER_MAX_GRENZE + 1), None, "darüber ungültig")
pruefe(minuten_pruefen(0), None, "0 ungültig")
pruefe(minuten_pruefen("abc"), None, "Text ungültig")
pruefe(minuten_pruefen(True), None, "Wahrheitswert ist keine Zahl")

print("=== Die Ablage ordnet und behält Vorgaben ===")
with tempfile.TemporaryDirectory(prefix="ruhe-") as tmp:
    a = Avatar(Path(tmp) / "avatar.json")
    pruefe(a.get_filler_ruhe(), (STANDARD_FILLER_MIN, STANDARD_FILLER_MAX), "Vorgabe 5–15")
    ok1, _ = a.setzen("filler_ruhe_min_minuten", 20)
    ok2, _ = a.setzen("filler_ruhe_max_minuten", 7)
    pruefe((ok1, ok2), (True, True), "beide gesetzt")
    pruefe(a.get_filler_ruhe(), (7, 20), "beim Lesen geordnet")
    ok3, meldung = a.setzen("filler_ruhe_min_minuten", 500)
    pruefe(ok3, False, "500 wird abgelehnt")
    pruefe("ungültig" in meldung, True, "und der Grund wird genannt")
    pruefe(a.get_filler_ruhe(), (7, 20), "nach der Ablehnung unverändert")
    # Neu laden: die Zahl liegt wirklich in der Datei.
    b = Avatar(Path(tmp) / "avatar.json")
    pruefe(b.get_filler_ruhe(), (7, 20), "nach dem Neuladen noch da")
    pruefe(b.als_json()["filler_ruhe_grenze"], [FILLER_MIN_GRENZE, FILLER_MAX_GRENZE],
           "die Oberfläche bekommt die Grenzen")

print("=== Das Werkzeug (Zuruf) ===")
with tempfile.TemporaryDirectory(prefix="ruhe-tool-") as tmp:
    st = State()
    a = Avatar(Path(tmp) / "avatar.json")
    st.rt = a
    f = Face(reg(), st)
    tb = Toolbox(Path(tmp) / "home", face=f)
    pruefe("ruhezeit" in tb.names(), True, "Werkzeug ist eingetragen")

    text = tb.call("ruhezeit", {})
    pruefe("5 bis 15" in text, True, f"ohne Angabe nennt die jetzige ({text[:40]}…)")

    text = tb.call("ruhezeit", {"von": "3", "bis": "9"})
    pruefe(a.get_filler_ruhe(), (3, 9), "setzt beide Grenzen")
    pruefe("3 bis 9" in text, True, "und bestätigt sie")

    tb.call("ruhezeit", {"von": "30", "bis": "10"})
    pruefe(a.get_filler_ruhe(), (10, 30), "vertauschte Angaben werden geordnet")

    text = tb.call("ruhezeit", {"von": "abc"})
    pruefe(a.get_filler_ruhe(), (10, 30), "Unsinn ändert nichts")
    pruefe("keine Zahl" in text, True, "und sagt warum")

    text = tb.call("ruhezeit", {"von": "500"})
    pruefe(a.get_filler_ruhe(), (10, 30), "zu groß ändert nichts")
    pruefe("Nicht gesetzt" in text, True, "und nennt den Grund")

    # Sperre je Ausdruck und Standzeit (04.12.2026): dieselbe Sache,
    # derselbe Weg — ein zweiter Speicher waere eine zweite Wahrheit.
    text = tb.call("ruhezeit", {})
    pruefe("Sperre je Ausdruck" in text, True, "ohne Angabe nennt auch die Sperre")
    pruefe("Standzeit" in text, True, "… und die Standzeit")

    tb.call("ruhezeit", {"sperre": "45"})
    pruefe(a.get_filler_sperre(), 45, "Sperre wird gesetzt")
    tb.call("ruhezeit", {"sekunden": "7"})
    pruefe(a.get_filler_sekunden(), 7, "Standzeit wird gesetzt")
    pruefe(a.get_filler_ruhe(), (10, 30), "die Ruhezeit bleibt dabei unberuehrt")

    text = tb.call("ruhezeit", {"sperre": "0"})
    pruefe(a.get_filler_sperre(), 45, "Sperre 0 aendert nichts")
    pruefe("Nicht gesetzt" in text, True, "und nennt den Grund")
    text = tb.call("ruhezeit", {"sekunden": "abc"})
    pruefe(a.get_filler_sekunden(), 7, "Unsinn aendert nichts")
    pruefe("keine Zahl" in text, True, "und sagt warum")

print(f"\n  {PASS} ok, {FAIL} FAIL")
sys.exit(0 if FAIL == 0 else 1)
