"""Werkzeugaufrufe als ausklappbare Zeile im Web-Chat (21.12.2026).

Geprüft wird der echte Code: `_werkzeugschritte` (Step -> schlanker dict),
der Weg ins Ereignis (`Session.emit` / `Session.ask`) und `Step` selbst
(Dauer und Weg werden an der Ausführungsstelle gemessen).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or (ROOT / "src"))))

from chimera.agent.loop import Result, Step, dauer_ms  # noqa: E402
from chimera.agent.session import Channel, Session, Turn, _werkzeugschritte  # noqa: E402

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


print("== Step: Dauer und Weg ==")
s = Step("tool", "ok", "read_file", 12, "nativ")
check("Step.dauer_ms", s.dauer_ms, 12)
check("Step.weg", s.weg, "nativ")
leer = Step("text", "hallo")
check("ohne Dauer: 0 (nicht gemessen)", leer.dauer_ms, 0)
check("ohne Weg: leer", leer.weg, "")

print("== dauer_ms: gemessen heisst mindestens 1 ==")
check("gemessene Dauer ist nie 0", dauer_ms(100.0, 100.0), 1)
check("0,4 ms runden auf 1", dauer_ms(100.0, 100.0004), 1)
check("12 ms bleiben 12", dauer_ms(100.0, 100.012), 12)
check("1,5 s runden auf 1500", dauer_ms(0.0, 1.5), 1500)

print("== _werkzeugschritte ==")
schritte = _werkzeugschritte([
    Step("text", "denke nach"),
    Step("tool", "3 Zeilen", "read_file", 5, "nativ"),
    Step("warn", "kleiner Hinweis", "read_file"),
    Step("error", "kaputt", "run_command"),
    Step("tool", "ok", "run_command", 1500, "text"),
])
check("nur tool-Schritte", len(schritte), 2)
check("Form: vier Felder", sorted(schritte[0].keys()),
      ["dauer_ms", "text", "weg", "werkzeug"])
check("erster: Werkzeug", schritte[0]["werkzeug"], "read_file")
check("erster: Text", schritte[0]["text"], "3 Zeilen")
check("erster: Dauer", schritte[0]["dauer_ms"], 5)
check("erster: Weg", schritte[0]["weg"], "nativ")
check("zweiter: Rückfall-Weg", schritte[1]["weg"], "text")
check("leer/None -> leere Liste", _werkzeugschritte(None), [])

print("== Turn und Ereignis ==")
t = Turn("web", "hi", "antwort", schritte=schritte)
check("Turn trägt schritte", len(t.schritte), 2)
check("Turn ohne Angabe: keine schritte", Turn("web", "hi", "antwort").schritte, [])


class FakeAgent:
    def __init__(self, result):
        self.result = result
        self.history = []
        self.kanal = []

    def run(self, prompt, *, kanal="", **kw):
        self.kanal.append(kanal)
        self.history.append({"role": "user", "content": prompt})
        return self.result


res = Result("Fertig.", [Step("tool", "ok", "read_file", 7, "nativ")],
             "ollama", "qwen", False, 1, {})
sess = Session(FakeAgent(res))
evs = []
sess.emit = lambda art, tuer, text="", ref="", gedacht="", schritte=None: evs.append(
    {"art": art, "text": text, "gedacht": gedacht, "schritte": schritte})
turn = sess.ask("bitte", Channel("web"))
check("ask: Antworttext", turn.text, "Fertig.")
check("ask: schritte im Turn", len(turn.schritte), 1)
check("ask: schritte im Ereignis", len(evs[-1]["schritte"]), 1)
check("ask: Werkzeug im Ereignis", evs[-1]["schritte"][0]["werkzeug"], "read_file")

# Gegenprobe: ohne Werkzeugschritte bleibt das Feld leer (kein Rauschen).
res2 = Result("Nur Text.", [Step("text", "fertig")], "ollama", "qwen", False, 0, {})
sess2 = Session(FakeAgent(res2))
evs2 = []
sess2.emit = lambda art, tuer, text="", ref="", gedacht="", schritte=None: evs2.append(
    {"art": art, "text": text, "schritte": schritte})
sess2.ask("hallo", Channel("web"))
check("ohne Werkzeuge: keine schritte", evs2[-1]["schritte"], [])

# emit: Feld nur mit Inhalt (wie gedacht)
ev = Session(FakeAgent(res)).emit  # echte Methode, nicht die Attrappe
print("== emit: schlank wie gedacht ==")
import inspect  # noqa: E402
quelle = inspect.getsource(Session.emit)
ok("emit kennt schritte") if "schritte" in quelle else bad("emit ohne schritte")
ok("emit nur bei Inhalt") if "if schritte:" in quelle else bad("emit schreibt immer")

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(1 if FAIL else 0)
