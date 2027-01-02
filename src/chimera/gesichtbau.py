"""Der Agent baut sein Gesicht selbst (DESIGN 3.3b, Nachtrag 15.11.2026).

Bestellung smilez 15.11.2026: *„… der Agent baut sein Gesicht selbst."* Das
Werkzeug `mood_anlegen` gab es seit dem, aber **niemand rief es auf** — wenn
niemand danach fragt, bleibt das Gesicht das eingebaute. Hier ist der eine
Aufrufer beim Dienststart.

Entscheidungen smilez (02.01.2027):
- **Anzahl:** hoechstens fuenf Ausdruecke in diesem einen Auftrag.
- **Kanal:** eigener Kanal ``gesicht`` (fuellt nicht den Verlauf der
  Hauptsitzung mit dem Bau).
- **Fehlschlag:** wird beim naechsten Dienststart erneut versucht. Ein
  eigener Merker ist nicht noetig — die Bedingung ist die Ablage selbst:
  nach einem erfolgreichen Bau steht ``moods.json`` da und ist nicht leer.
- **Spaeter:** ``mood_anlegen`` bleibt im normalen Turn verfuegbar wie
  bisher; der Agent darf auch auf Zuruf weiterbauen.

Die Zustandsseite dazu steht in ``agent/face.py``: ein eigener Ausdruck, der
wie ein Zustand heisst (``DENKT``), zeigt ihn der Zustand ``denkt`` vor den
eingebauten Kandidaten („Name = Zustand").
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

#: Wie der Bau-Auftrag im Verlauf heisst. Eigener Kanal, nicht `haupt`.
KANALNAME = "gesicht"

#: Hoechstens so viele Ausdruecke im einen Bau-Auftrag (Entscheidung smilez).
MAX_AUSDRUECKE = 5


def _auftrag() -> str:
    """Der Auftrag an das Modell -- die Zustandsnamen kommen aus der Tabelle."""
    from .agent.face import STATE_MOODS

    namen = ", ".join(sorted(z.upper() for z in STATE_MOODS))
    return f"""Du hast noch kein eigenes Gesicht: es gibt keine eigenen Ausdruecke.

Baue dir eines. Hoechstens {MAX_AUSDRUECKE} neue Ausdruecke, jeder mit dem
Werkzeug mood_anlegen:
- `von` nennt einen vorhandenen Ausdruck als Vorbild — die Liste gibt `moods`.
- `felder` ist ein JSON-Objekt mit dem, was du anders willst, z. B.
  {{"mouth": {{"style": "smile"}}}}.
- Eingebaute Namen sind geschuetzt; waehle eigene Namen (A-Z, 0-9, _).
- Soll ein Ausdruck einen deiner Zustaende zeigen, gib ihm den Namen des
  Zustands: {namen}. Ein so benannter Ausdruck tritt fuer diesen Zustand an
  die Stelle des eingebauten.

Baue nur, was dir wirklich fehlt — keine Sammlung auf Vorrat. Antworte am
Ende in einem Satz, was du gebaut hast."""


def braucht_bau(home: str | Path) -> bool:
    """Fehlt ``moods.json`` in ``home`` oder steht nichts drin?

    „Leer" heisst: keine Eintraege in ``moods``. Eine kaputte Datei gilt als
    fehlend — dann darf der Agent sie neu bauen (die Ablage schreibt atomar;
    was kaputt dort liegt, stammt nicht von ihr).
    """
    p = Path(home) / "moods.json"
    try:
        if not p.exists():
            return True
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    if isinstance(d, dict):
        return not [m for m in (d.get("moods") or []) if isinstance(m, dict)]
    if isinstance(d, list):
        return not d
    return True


def bauen(session, home: str | Path) -> bool:
    """Den einen Bau-Auftrag stellen. Rueckgabe: steht danach etwas in der Ablage?

    Wirft nicht: ein gescheiterter Bau ist kein Dienstfehler — beim naechsten
    Start wird es neu versucht (Entscheidung „naechster Start").
    """
    from .agent.session import Channel

    session.ask(_auftrag(), Channel(KANALNAME, mode="text"))
    gebaut = not braucht_bau(home)
    if gebaut:
        log.info("Gesicht bauen: eigene Ausdruecke liegen jetzt in %s",
                 Path(home) / "moods.json")
    else:
        log.warning("Gesicht bauen: nichts angelegt — naechster Dienststart "
                    "versucht es erneut")
    return gebaut
