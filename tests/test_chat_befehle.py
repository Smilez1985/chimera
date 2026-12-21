"""Eigene Befehle als Dateien (21.12.2026).

Geprüft am echten Code:

1. `Session.befehle()` liest `<heim>/befehle/*.md` (Name = Dateiname),
   `description:` aus dem Frontmatter wird zur Beschreibung, der Rest
   ist der Text.
2. Ohne Frontmatter geht es auch (Text = ganze Datei).
3. Nur `.md`, keine versteckten Dateien, nach Namen sortiert.
4. Ohne Heim (Attrappe) -> leere Liste, kein Fehler.

Die Platzhalter ($ARGUMENTS, $1 …) setzt der Chat ein — `befehlFuellen` in
chat.js, geprüft in tests/js/chat_eingabe.mjs.

Aufruf: python3 tests/test_chat_befehle.py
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
    def __init__(self, heim=None):
        self.history = []
        self.tools = type("T", (), {"heim": heim})() if heim else None


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        heim = Path(td)
        ordner = heim / "befehle"
        ordner.mkdir()
        (ordner / "zusammenfassen.md").write_text(
            "---\ndescription: Fasst den Verlauf zusammen\n---\n"
            "Fasse zusammen: $ARGUMENTS\n", encoding="utf-8")
        (ordner / "ohne.md").write_text("Nur Text mit $1 und $2\n", encoding="utf-8")
        (ordner / ".versteckt.md").write_text("x", encoding="utf-8")
        (ordner / "notiz.txt").write_text("x", encoding="utf-8")

        s = Session(FakeAgent(heim))
        b = s.befehle()
        check("zwei md-Befehle", [x["name"] for x in b], ["ohne", "zusammenfassen"])
        z = [x for x in b if x["name"] == "zusammenfassen"][0]
        check("Beschreibung aus dem Frontmatter", z["beschreibung"],
              "Fasst den Verlauf zusammen")
        check("Text ohne Frontmatter", z["text"].strip(), "Fasse zusammen: $ARGUMENTS")
        o = [x for x in b if x["name"] == "ohne"][0]
        check("ohne Frontmatter: Beschreibung leer", o["beschreibung"], "")
        check("ohne Frontmatter: Text ganz", o["text"].strip(), "Nur Text mit $1 und $2")

        # beschreibung: (deutsch) wird auch angenommen
        (ordner / "de.md").write_text(
            "---\nbeschreibung: Deutsch\n---\nText\n", encoding="utf-8")
        b2 = s.befehle()
        check("beschreibung: wird gelesen",
              [x["beschreibung"] for x in b2 if x["name"] == "de"], ["Deutsch"])

        # Kein Ordner: leere Liste
        s2 = Session(FakeAgent(Path(td) / "nichts_da"))
        check("ohne Ordner: leer", s2.befehle(), [])

    s3 = Session(FakeAgent())
    check("ohne Heim (Attrappe): leer", s3.befehle(), [])

    print()
    print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
