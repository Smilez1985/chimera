"""Das Ruhegesicht ist das Agentengesicht (DESIGN, Regel „Sprechgesicht" 6).

Fund am Pi (15.11.2026): `set_face CHAOS` meldete „Ausdruck gesetzt", die
nächste Nachricht trug trotzdem `[Gesicht: active=mood_idle]` — `wartet`
überschrieb am Turn-Ende jedes Gesicht mit IDLE. Auf dem Display war damit
nichts zu sehen, egal was der Agent setzte.

Geprüft wird der echte `Face` an der echten Bibliothek und einem echten
`State`; kein Nachbau der Entscheidung.

Aufruf: python3 tests/test_ruhegesicht.py [--gegenprobe]
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# CHIMERA_SRC laesst die Gegenprobe eine veraenderte Kopie pruefen, ohne den
# echten Quellbaum anzufassen (Muster aus test_freigabe_erinnerung.py).
sys.path.insert(0, str(Path(os.environ.get("CHIMERA_SRC") or ROOT / "src")))

from chimera.agent.face import Face  # noqa: E402
from chimera.mood.registry import Registry  # noqa: E402
from chimera.render.avatar import State  # noqa: E402

GEGENPROBE = "--gegenprobe" in sys.argv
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

BIB = ROOT / "data" / "moods-builtin.json"

class Uhr:
    """Einsetzbare Uhr: die Haltezeit (HALT_S) wird ohne Warten geprüft."""
    def __init__(self) -> None:
        self.t = 100.0
    def __call__(self) -> float:
        return self.t
    def vor(self, sekunden: float) -> None:
        self.t += sekunden


def neues_face() -> tuple[Face, State, Uhr]:
    reg = Registry.load(BIB)
    st = State()
    uhr = Uhr()
    return Face(reg, st, clock=uhr), st, uhr

print("== ohne Agentenwahl bleibt die Ruhe IDLE ==")
face, st, uhr = neues_face()
face.show_state("wartet")
check("frisch: wartet -> IDLE", st.mood_name, "IDLE")

print("== ein stehendes Gesicht (endlos) überlebt den Turn ==")
face, st, uhr = neues_face()
# ROCK hat keine dauer_s: ein endloser Ausdruck ist das stehende Gesicht
# und braucht keine harte Laufzeit (smilez, 15.11.2026).
face.set_by_name("ROCK")
check("set_face zeigt ROCK", st.mood_name, "ROCK")
face.show_state("wartet")
check("nach wartet steht weiter ROCK", st.mood_name, "ROCK")

print("== ein Zustand ueberdeckt das Gesicht BEGRENZT, danach kommt es zurueck ==")
# GEÄNDERT 09.12.2026 (smilez: *„Wenn er es im Turn setzt soll es
# denken/arbeiten/tooluse fuer 30 Sekunden ueberschreiben … dann greift wieder
# das System"*). Vorher loeste der Zustand das Gesicht SOFORT ab; ein einmal
# gesetztes Gesicht war damit nie zu sehen.
face.show_state("denkt")
check("denkt ueberdeckt ROCK noch nicht (Frist laeuft)", st.mood_name, "ROCK")
uhr.vor(31)                       # AGENT_STAND_S ist abgelaufen
face.show_state("denkt")
# "denkt" zeigt seit 25.11.2026 THINKING (Denkblase); CURIOUS ist der
# Rueckfall fuer ein Gesicht ohne THINKING in der Bibliothek.
check("nach der Frist zeigt denkt seinen Ausdruck", st.mood_name, "THINKING")
face.show_state("wartet")
check("danach wieder ROCK", st.mood_name, "ROCK")
# Sprechen bricht die Frist wie ein Reflex (Mund, Regel Sprechgesicht) --
# danach gilt wieder das Agentengesicht.
face.show_state("spricht")
check("spricht zeigt SPEAK (bricht die Frist)", st.mood_name, "SPEAK")
face.show_state("wartet")
check("danach wieder ROCK", st.mood_name, "ROCK")

print("== ein endlicher Ausdruck sperrt bis zu seinem Ende ==")
# BONG bringt dauer_s = 13 s mit (ein Zug). Das Modell kann ihn verlängern,
# aber nicht abschneiden — und bis dahin kommt kein Zustand dran.
face, st, uhr = neues_face()
face.set_by_name("BONG", dauer=2)
check("set_face zeigt BONG", st.mood_name, "BONG")
face.show_state("arbeitet")
check("arbeitet kann BONG nicht ablösen", st.mood_name, "BONG")
uhr.vor(13.5)
face.show_state("arbeitet")
check("nach dem Zug darf der Zustand ran", st.mood_name, "WORK")

print("== ein Zustandsausdruck bleibt nicht in der Ruhe stehen ==")
# WORK/CHAOS behaupten eine Tätigkeit. Steht der Agent still, wäre das eine
# Lüge über den Zustand (smilez: „da das llm momentan nicht arbeitet ist der
# Zustand gelogen").
face, st, uhr = neues_face()
face.set_by_name("CHAOS", hard=True)
face.show_state("wartet")
check("CHAOS behauptet 'verwirrt' -> Ruhe ist IDLE", st.mood_name, "IDLE")

print("== ein gelöschter Ausdruck fällt auf IDLE zurück ==")
face, st, uhr = neues_face()
face.set_by_name("CHAOS", hard=True)
face.moods.remove("CHAOS")
face._last_state = None          # neuer Turn: der Zustand wird neu gemeldet
try:
    face.show_state("wartet")
    ergebnis = st.mood_name
except Exception as exc:         # noqa: BLE001 — ein Absturz ist ein Fehlschlag
    ergebnis = type(exc).__name__
check("gelöschter Ausdruck -> IDLE", ergebnis, "IDLE")

print("== die Meldung, die das Modell sieht, nennt das Agentengesicht ==")
face, st, uhr = neues_face()
face.set_by_name("ROCK")
face.show_state("wartet")
check("mood_name ist der Agentenausdruck", st.mood_name, "ROCK")

if GEGENPROBE:
    # Die Gegenprobe verfälscht das Verhalten im Speicher: `wartet` fällt
    # wieder auf IDLE zurück, wie vor der Änderung.
    print("== Gegenprobe: altes Verhalten (wartet -> IDLE) muss rot werden ==")
    face, st, uhr = neues_face()
    face.set_by_name("CHAOS", hard=True)
    face._ruhegesicht = lambda: False        # das alte Verhalten
    face._last_state = None
    face.show_state("wartet")
    check("Gegenprobe: CHAOS bleibt", st.mood_name, "CHAOS")

print()
print(f"Ergebnis: {PASS} ok, {FAIL} fehlgeschlagen")
sys.exit(0 if FAIL == 0 else 1)
