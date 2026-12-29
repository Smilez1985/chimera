"""@-Dateireferenz im Chat (20.12.2026).

Geprüft wird die Kette am echten Code:

1. `Session.at_pfade` findet die @-Namen im Text (nur am Wortanfang; eine
   Mail-Adresse ist keine Dateireferenz).
2. `Session.dateien` listet Dateien unter dem Heim des Agenten (relativ,
   ohne Verstecktes, ohne sitzungen-ablage/logs).
3. `Session.dateien_lesen` liest die Datei (gekürzt bei DATEI_MAX), lässt
   Pfade außerhalb des Heims (`..`, absoluter Pfad) weg.
4. `Session.ask` gibt die Anhänge als `dateien=` an `Agent.run`; `Agent`
   hängt sie als Systemmeldung mit `_quelle: datei` in den Verlauf — der
   Text des Nutzers bleibt, wie er getippt wurde.

Aufruf: python3 tests/test_chat_dateien.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.session import Session  # noqa: E402

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def check(m, ist, soll):
    global PASS, FAIL
    if ist == soll:
        ok(m)
    else:
        FAIL += 1
        print(f"  FAIL  {m} -- erwartet {soll!r}, bekam {ist!r}")


class FakeAgent:
    """Nur so viel wie Session.ask braucht."""

    def __init__(self, heim: Path):
        self.history = []
        self.seen_kwargs = []
        self.tools = type("T", (), {"heim": heim})()

    def run(self, prompt, *, kanal="", **kw):
        self.seen_kwargs.append(kw)
        return type("R", (), {"text": "ok", "provider": "", "model": "",
                              "tool_calls": 0, "fell_back": False,
                              "verbrauch": {}})()


def main() -> int:
    check("at_pfade: ein Name", Session.at_pfade("siehe @arbeit/a.md"), ["arbeit/a.md"])
    check("at_pfade: doppelt nur einmal",
          Session.at_pfade("@a.md und noch @a.md"), ["a.md"])
    check("at_pfade: am Anfang", Session.at_pfade("@b.md"), ["b.md"])
    check("at_pfade: Mail ist keine Referenz",
          Session.at_pfade("schreib an a@example.com"), [])
    check("at_pfade: leer", Session.at_pfade(""), [])

    with tempfile.TemporaryDirectory() as td:
        # Heim ist ein Unterordner, damit ein Geschwister („..") etwas
        # EXISTIERENDES außerhalb gibt — sonst prüfte der Test nichts.
        heim = Path(td) / "heim"
        heim.mkdir()
        (Path(td) / "secret.txt").write_text("GEHEIM", encoding="utf-8")
        (heim / "arbeit").mkdir()
        (heim / "arbeit" / "notiz.md").write_text("Inhalt der Notiz\n", encoding="utf-8")
        (heim / "arbeit" / "versteckt.txt").write_text("x", encoding="utf-8")
        (heim / ".geheim.txt").write_text("x", encoding="utf-8")
        (heim / "sitzungen-ablage").mkdir()
        (heim / "sitzungen-ablage" / "verlauf.jsonl").write_text("{}", encoding="utf-8")
        (heim / "gross.txt").write_text("a" * 100, encoding="utf-8")

        ag = FakeAgent(heim)
        s = Session(ag)

        liste = s.dateien()
        check("dateien: findet die Arbeitsdatei", "arbeit/notiz.md" in liste, True)
        check("dateien: kein Verstecktes", any(x.startswith(".") or "/." in x for x in liste), False)
        check("dateien: kein Verlauf",
              any(x.startswith("sitzungen-ablage") for x in liste), False)
        check("dateien: Filter q", s.dateien("notiz"), ["arbeit/notiz.md"])

        anhang = s.dateien_lesen("schau in @arbeit/notiz.md bitte")
        check("dateien_lesen: eine Datei", len(anhang), 1)
        check("dateien_lesen: relaiver Pfad", anhang[0][0], "arbeit/notiz.md")
        check("dateien_lesen: Inhalt", anhang[0][1], "Inhalt der Notiz\n")

        check("dateien_lesen: .. bleibt draußen",
              s.dateien_lesen("@../secret.txt"), [])
        check("dateien_lesen: absolut bleibt draußen",
              s.dateien_lesen("@/etc/passwd"), [])
        check("dateien_lesen: fehlt -> leer", s.dateien_lesen("@gibt_es_nicht.txt"), [])

        # Kürzen: DATEI_MAX ist die Grenze, mit Hinweis.
        s.DATEI_MAX = 10
        kurz = s.dateien_lesen("@gross.txt")
        check("dateien_lesen: gekürzt", len(kurz[0][1]) < 100, True)
        check("dateien_lesen: Kürzung genannt", "gekürzt" in kurz[0][1], True)

        # ask gibt die Anhänge als dateien= an den Agenten weiter.
        from chimera.agent.session import Channel  # noqa: E402

        s.ask("schau in @arbeit/notiz.md", Channel("web"))
        check("ask: dateien übergeben", "dateien" in ag.seen_kwargs[-1], True)

    print()
    print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
