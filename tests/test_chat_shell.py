"""!-Shell-Durchgriff im Chat (OpenCode-Muster, 21.12.2026).

Geprüft am echten Code:

1. `Session.shell("ls")` ruft das Werkzeug `run_command` mit
   `{"command": "ls"}` — dieselbe Prüfung/der same Ausführer wie beim
   Agenten, keine eigene Shell.
2. Die Ausgabe geht als eigene Nachricht in den Verlauf (`[Shell] $ …`),
   damit das Modell sie im nächsten Turn sieht.
3. Ein leerer Befehl tut nichts und sagt es.

Aufruf: python3 tests/test_chat_shell.py
"""
from __future__ import annotations

import os
import sys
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


class FakeTools:
    def __init__(self):
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, args))
        return "hallo\n"


class FakeAgent:
    def __init__(self):
        self.history = []
        self.tools = FakeTools()


def main() -> int:
    ag = FakeAgent()
    s = Session(ag)

    r = s.shell("  ls -la  ")
    check("shell: run_command gerufen", ag.tools.calls, [("run_command", {"command": "ls -la"})])
    check("shell: Ausgabe zurück", r.get("ausgabe"), "hallo\n")
    check("shell: Nachricht im Verlauf", len(ag.history), 1)
    check("shell: Verlauf nennt den Befehl",
          ag.history[0]["content"].startswith("[Shell] $ ls -la"), True)
    check("shell: Verlauf trägt die Ausgabe", "hallo" in ag.history[0]["content"], True)
    check("shell: Rolle user", ag.history[0]["role"], "user")

    leer = s.shell("   ")
    check("shell: leerer Befehl -> Fehler", "fehler" in leer, True)
    check("shell: leerer Befehl ruft nichts", len(ag.tools.calls), 1)

    print()
    print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
