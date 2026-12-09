"""Ein ablaufender Ausdruck darf einen laufenden Zustand nicht überholen.

Befund am Pi (28.11.2026, aus dem Dienstprotokoll): Der Agent war in Runde 9
(Denken), das Panel zeigte **IDLE** — und blieb dort, bis die nächste Runde
wieder `denkt` meldete. Ursache: `_ablauf()` und `_filler_ablauf()` setzten
das Ruhegesicht, ohne zu prüfen, ob gerade ein Zustand (THINKING, WORK, SPEAK)
angezeigt wird.

Geprüft wird der echte `Face` mit der echten Bibliothek und einem echten
`State`; die Uhr ist eingesetzt, damit der Test nicht wartet.

Aufruf: python3 tests/test_gesicht_zustand_dauer.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.face import Face  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402
from chimera.render.avatar import State  # noqa: E402

BUILTIN = ROOT / "data" / "moods-builtin.json"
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


class Uhr:
    """Eine Uhr, die nur vorrueckt, wenn der Test es sagt."""

    def __init__(self, start: float = 1000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def vor(self, sekunden: float) -> None:
        self.t += sekunden


def bau():
    reg = Registry.load(BUILTIN, capacity=500)
    uhr = Uhr()
    f = Face(reg, State(), clock=uhr)
    return f, uhr


print("== Ein Ausdruck läuft ab, während der Agent denkt ==")
f, _uhr = bau()
f.show_state("denkt")
pruefe(f.state.mood_name, "THINKING", "Denken zeigt THINKING")
# Der Renderer meldet: ein früher gesetzter Ausdruck mit Dauer ist vorbei.
f._ablauf(None)
pruefe(f.state.mood_name, "THINKING", "nach dem Ablauf steht weiter THINKING")
pruefe(f._last_state, "denkt", "der Zustand gilt weiter (kein Leerlauf-Merker)")

print("\n== Dasselbe für einen endenden Filler ==")
f2, _ = bau()
f2.show_state("arbeitet")
pruefe(f2.state.mood_name, "WORK", "Arbeiten zeigt WORK")
f2._filler_ablauf(None)
pruefe(f2.state.mood_name, "WORK", "nach dem Filler-Ende steht weiter WORK")

print("\n== Ohne Zustand räumt der Ablauf wie bisher auf ==")
f3, _ = bau()
f3.show_state("wartet")
f3._ablauf(None)
pruefe(f3.state.mood_name, "IDLE", "ohne Zustand bleibt das Ruhegesicht IDLE")
pruefe(f3._last_state, "", "der Merker wird geleert")

print("\n== Der Zustand endet, danach gilt wieder das Ruhegesicht ==")
f4, _ = bau()
f4.show_state("denkt")
f4._ablauf(None)
pruefe(f4.state.mood_name, "THINKING", "während des Zustands: THINKING")
f4.show_state("wartet")
pruefe(f4.state.mood_name, "IDLE", "nach dem Zustand: IDLE")

print("\n== Ein gesetzter Ausdruck mit Dauer hält weiterhin den Zustand auf ==")
f5, uhr = bau()
f5.set_by_name("BONG", dauer=3)
pruefe(f5.state.mood_name, "BONG", "BONG steht")
f5.show_state("denkt")
pruefe(f5.state.mood_name, "BONG", "ein laufender Ausdruck bleibt (Regel: ganz laufen)")
uhr.vor(4)
f5._ablauf(None)
pruefe(f5.state.mood_name, "THINKING", "nach seiner Dauer kommt der Zustand durch")

print("\n== set_face ueberdeckt den Zustand BEGRENZT (09.12.2026) ==")
# GEÄNDERT 09.12.2026 (smilez: *„Wenn er es im Turn setzt soll es
# denken/arbeiten/tooluse fuer 30 Sekunden ueberschreiben … dann greift wieder
# das System"*). Vorher galt: der Zustand gewinnt, der Ausdruck wird nur
# gemerkt. Damit war ein liebevoll gebautes Gesicht nie zu sehen.
f6, uhr6 = bau()
f6.show_state("denkt")
pruefe(f6.state.mood_name, "THINKING", "Denken zeigt THINKING")
f6.set_by_name("BONG")
pruefe(f6.state.mood_name, "BONG", "set_face ueberdeckt den Zustand (bis zur Dauer)")
uhr6.vor(14)              # BONG bringt dauer_s = 13 s mit
f6._ablauf(None)
pruefe(f6.state.mood_name, "THINKING", "nach seiner Dauer kommt der Zustand zurueck")
# GEÄNDERT 09.12.2026: Ein Ausdruck, der einen Zustand ueberdeckte, ist nach
# seiner Frist ein EREIGNIS, kein stehendes Gesicht. Er wird deshalb nicht
# als Agentengesicht gemerkt -- sonst kaeme er nach jedem Turn zurueck, obwohl
# er laengst vorbei ist.
pruefe(f6._agent_mood, "", "nach der Frist ist kein Agentengesicht gemerkt")
f6.show_state("wartet")
pruefe(f6.state.mood_name, "IDLE", "in der Ruhe steht IDLE")

print("\n== Ein Filler kommt gegen den Zustand nicht durch ==")
f7, _ = bau()
f7.show_state("arbeitet")
pruefe(f7.set_filler("COFFEE"), {}, "set_filler wird abgelehnt (leeres Ergebnis)")
pruefe(f7.state.mood_name, "WORK", "WORK bleibt stehen")

print("\n== Etwas anderes setzt das Mood: der Zustand setzt nach ==")
f8, _ = bau()
f8.show_state("arbeitet")
f8.state.set_mood(f8.moods.get("IDLE"))     # z. B. ein alter Pfad oder ein Fehler
pruefe(f8.state.mood_name, "IDLE", "fremd gesetzt: IDLE")
f8.show_state("arbeitet")
pruefe(f8.state.mood_name, "WORK", "derselbe Zustand setzt sich durch (kein Merker)")

print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(0 if FAIL == 0 else 1)
