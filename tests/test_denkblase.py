"""Denkgesicht: Blase mit zwei gegenläufigen Zahnrädern (smilez, 25.11.2026).

Bestellung, wörtlich: *„es fehlt ein thinking mood mit drehenden zanrädern …
2 gegenläufige über Kopf, in Denkblase möglich?"* und *„bitte neu zeichnen"*.

Geprüft wird am echten Code:

* `THINKING` steht in der Bibliothek, geht ohne Korrektur durch den Validator
  und trägt die Denkblase als Zubehör.
* `denkt` wählt `THINKING` zuerst (Regel „Sprechgesicht").
* Der Drehwinkel hängt am **Bildzähler** und läuft für die beiden Räder
  **gegenläufig** — ein festgenagelter Winkel fällt auf.
* Der Renderer zeichnet das Gesicht ohne Fehler und nicht leer.

Aufruf: python3 tests/test_denkblase.py
Gegenprobe: python3 tests/gegenprobe_denkblase.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent import face as facemod  # noqa: E402
from chimera.display.panel import NullPanel  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402
from chimera.mood.validate import validate  # noqa: E402
from chimera.render import avatar as avatarmod  # noqa: E402
from chimera.render.avatar import NoisyRenderer, State  # noqa: E402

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


d = json.loads((ROOT / "data" / "moods-builtin.json").read_text("utf-8"))
M = {m["name"]: m for m in d["moods"]}

print("=== Der Ausdruck selbst ===")
pruefe("THINKING" in M, True, "THINKING steht in der Bibliothek")
geprueft, bericht = validate(M["THINKING"])
pruefe(bericht.clean, True, "Validator ohne Korrektur")
pruefe(list(geprueft["accessory"]["type"]), ["denkblase"], "trägt die Denkblase")

print("=== Der Zustand wählt ihn ===")
pruefe(facemod.STATE_MOODS["denkt"][0], "THINKING", "denkt -> THINKING zuerst")
pruefe("CURIOUS" in facemod.STATE_MOODS["denkt"], True, "CURIOUS bleibt als Rückfall")

print("=== Die Räder drehen, und zwar gegenläufig ===")
w = avatarmod.zahnrad_winkel
pruefe(w(0), 0.0, "Bild 0 steht bei 0")
pruefe(w(10) > w(5), True, "der Winkel wächst mit dem Bild")
pruefe(w(10, -1.0), -w(10, 1.0), "zweites Rad läuft rückwärts")
pruefe(w(10) != w(10, -1.35), True, "beide Räder stehen nicht gleich")

print("=== Der Renderer zeichnet es ===")
reg = Registry()
for m in d["moods"]:
    reg.add(m)
st = State()
r = NoisyRenderer(st, NullPanel())
st.mood, st.mood_name = reg.get("THINKING"), "THINKING"
r.frame = 0.0
img = r.render()
pruefe(img.size[0] > 0 and img.size[1] > 0, True, "Bild entstanden")
farben = {p for p in img.getdata()}
pruefe(len(farben) > 3, True, "das Bild ist nicht leer")
# Die Blase sitzt über dem Kopf: dort muss es helle Wolkenpixel geben.
w_px, h_px = img.size
kopf = img.crop((0, 0, w_px, int(h_px * 0.35)))
hell = sum(1 for p in kopf.getdata() if p[0] > 230 and p[1] > 235 and p[2] > 240)
pruefe(hell > 20, True, "Wolkenpixel über dem Kopf")

print(f"\n  {PASS} ok, {FAIL} FAIL")
sys.exit(0 if FAIL == 0 else 1)
