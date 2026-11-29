#!/usr/bin/env python3
"""Der Agent sagt dem Modell, was `preflight` an den Argumenten repariert hat.

Befund F1 der Durchsicht vom 04.10.2026: `preflight()` reparierte still
(abgeschnittenes JSON, überzählige Felder) und der Kommentar an der Stelle
behauptete „Es wird verworfen und **gesagt**". Gesagt wurde nichts —
`rep.steps` hatte keinen Leser. Das Modell erfuhr nie, dass sein Aufruf
verändert wurde, und schickte denselben Fehler beim nächsten Mal wieder.

Geprüft wird über den **Verlauf**, den der Agent dem Anbieter übergibt
(nicht über eine nachgebaute Logik: derselbe Weg wie
`tests/test_denktext_rueckweg.py`).

Gegenprobe: `tests/gegenprobe_preflight_notiz.py`.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# CHIMERA_SRC laesst die Gegenprobe eine veraenderte Kopie pruefen, ohne den
# echten Quellbaum anzufassen (Muster aus test_agent.py).
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.loop import Agent  # noqa: E402
from chimera.agent.sohelper import Ausfuehrer  # noqa: E402
from chimera.agent.tools import ToolSpec, Toolbox  # noqa: E402
from chimera.provider.base import (  # noqa: E402
    Access, CostClass, Reply,
)

PASS = FAIL = 0


def ok(m: str) -> None:
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m: str) -> None:
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def check(m: str, got, want) -> None:
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")


class StubRegistry:
    """Zwei Antworten: ein Aufruf mit überzähligem Feld, dann der Schluss.

    Die Argumente sind **absichtlich** so gebaut, dass `preflight` etwas
    verwerfen muss: `quatsch` steht nicht in den Parametern des Werkzeugs.
    """

    def __init__(self) -> None:
        self.antworten = [
            Reply("", "stub", "m", Access.LOCAL, CostClass.FREE,
                  werkzeuge=[{"name": "zaehle", "argumente":
                              {"text": "a", "quatsch": 1}}]),
            Reply("Fertig.", "stub", "m", Access.LOCAL, CostClass.FREE),
        ]
        self.gesehen: list[dict] = []

    def resolve(self, task):
        return [(self, "m")]

    def call(self, task, prompt, history=None, system=None, **kw):
        self.gesehen.append({"verlauf": [dict(m) for m in (history or [])], **kw})
        return self.antworten.pop(0)


print("== F1: preflight-Notiz erreicht das Modell")

with tempfile.TemporaryDirectory() as td:
    tb = Toolbox(Path(td), ausfuehrer=Ausfuehrer(Path(td) / "kein.sock"))
    # Ein harmloses Werkzeug mit genau einem Parameter.
    tb.add(ToolSpec(name="zaehle", description="zählt Zeichen",
                    params={"text": "Text"}, required=("text",)),
           lambda text: f"{len(text)} Zeichen")
    reg = StubRegistry()
    ergebnis = Agent(reg, tb).run("zähl was")

    check("zwei Anbieteraufrufe", len(reg.gesehen), 2)
    zweiter = reg.gesehen[1]["verlauf"]
    texte = [m.get("content", "") for m in zweiter]

    notiz = [t for t in texte if "unbekannte Felder verworfen" in t]
    check("genau eine Notiz im Verlauf", len(notiz), 1)
    if notiz:
        ok("Notiz nennt das Feld") if "quatsch" in notiz[0] else bad(
            f"Feld nicht genannt: {notiz[0]!r}")
        ok("Notiz sagt, was passiert ist") if "verworfen" in notiz[0] else bad(
            f"Grund fehlt: {notiz[0]!r}")

    # Die Notiz gehört in die **Werkzeugnachricht**: die ist die Stelle, die
    # das Modell in der nächsten Runde sicher liest. (Beim Textweg ist es
    # eine eigene Nachricht davor — beides ist zulässig, „irgendwo im
    # Verlauf" wäre es nicht: dort wird sie auf Dauer verdichtet und fällt
    # weg.)
    traeger = [m for m in zweiter if "unbekannte Felder" in m.get("content", "")]
    check("Notiz hängt an der Werkzeugnachricht", [m.get("role") for m in traeger], ["tool"])
    ok("Notiz steht vor dem Werkzeugergebnis") if traeger and traeger[0]["content"].index(
        "unbekannte Felder") < traeger[0]["content"].index("Zeichen") else bad(
            "Notiz steht nicht vor dem Ergebnis")

    # Und das Werkzeug lief trotzdem — das Feld ist ein Tippfehler, kein Angriff.
    ok("Aufruf wurde ausgeführt") if ergebnis.text == "Fertig." else bad(
        f"Ergebnis: {ergebnis.text!r}")
    schritte = [s for s in ergebnis.steps if s.kind == "warn"]
    check("Warnschritt für die Notiz", len(schritte), 1)

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
