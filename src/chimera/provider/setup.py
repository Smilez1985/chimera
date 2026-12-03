"""Ersteinrichtung: suchen, vorschlagen, nicht entscheiden.

Beim ersten Lauf soll Chimera benutzbar sein, ohne dass jemand eine
Konfigurationsdatei schreibt. Also wird gesucht, was erreichbar ist, und
daraus ein **Vorschlag** gebaut.

Ein Vorschlag, kein Zwang (Regel 10g): Was gefunden wurde, wird benannt.
Was vermutet wird, wird als Vermutung benannt. Der Nutzer sieht die
Zuordnung und ändert jede Zeile, die ihm nicht passt.

Die Zuordnung folgt den Kosten: Was nichts kostet, bekommt die häufigen
Aufgaben; das Gespräch bekommt das beste verfügbare Modell.
"""

from __future__ import annotations

import logging

from .anthropic import ClaudeApiConnector, ClaudeSubscriptionConnector
from .base import CostClass, LLMError
from . import gateway
# Der direkte Ollama-Weg ist entfallen (Regel 5n): kein Netz im Dienst.
from .registry import Registry, Strategy, Target

log = logging.getLogger(__name__)

#: Die Aufgaben, für die Chimera Modelle braucht. Reihenfolge nach
#: Anspruch -- oben das teuerste.
TASKS = {
    "gespraech": "Unterhaltung, Werkzeuge, Kontext — braucht das beste Modell",
    "mood_erfindung": "neue Ausdrücke erfinden — Struktur zählt, nicht Weltwissen",
    "umgebung": "Geräuschlage deuten — knapp und häufig",
    "zusammenfassen": "Verlauf verdichten — läuft im Hintergrund",
    "titel": "Benennen, Aufräumen — trivial",
}

#: Welche Aufgaben mit einem kleinen, billigen Modell auskommen.
CHEAP_TASKS = ("mood_erfindung", "umgebung", "zusammenfassen", "titel")


def build_registry(*, probe_network: bool = True) -> tuple[Registry, list[str]]:
    """Anbieter aufnehmen, die eingerichtet oder erreichbar sind.

    Liefert die Registry und die Zeilen für das Protokoll. Aufgenommen
    wird auch, was gerade nicht antwortet — nur so kann der Nutzer sehen,
    *dass* es eingetragen ist (und warum es nicht geht).
    """
    reg = Registry()
    notes: list[str] = []

    # --- Ollama: nur ueber das Gateway (Regel 5n) -------------------------
    # Der Dienst hat kein Netz mehr (IPAddressDeny=any in der Unit): Ein
    # direkter Weg waere nicht langsam, sondern unmoeglich. Deshalb gibt es
    # keinen Rueckfall mehr -- antwortet das Gateway nicht, ist der Anbieter
    # "nicht verfuegbar", und die Kette faellt auf den naechsten zurueck.
    # **Jeder** Anbieter aus der Anbieterliste, nicht nur Ollama (14.11.):
    # Der Connector spricht den, dessen Kennung er traegt. Damit ist DeepSeek
    # im Gespraech waehlbar -- vorher stand hier fest "ollama".
    anbieter = []
    if gateway.erreichbar():
        notes.append("Gateway: erreichbar ✓")
        try:
            # `anfragen` liefert ein Objekt; ohne die Annotation haelt ty
            # jede Feldlesung fuer beliebig (`object`) und meldet die
            # Schleife unten als "moeglicherweise nicht iterierbar".
            liste: dict = gateway.anfragen({"op": "anbieter_liste"})
        except LLMError as exc:
            liste = {"ok": False, "fehler": {"text": str(exc)}}
        for eintrag in (liste.get("anbieter") or []):
            typ = eintrag.get("typ") or ""
            # Welche Typen ein Chat-Modul haben, steht **einmal** in
            # `gateway.CHAT_TYPEN` -- nicht als zweite Liste hier (sonst
            # laufen sie auseinander, sobald ein Anbieter dazukommt).
            if typ not in gateway.CHAT_TYPEN:
                notes.append(f"{eintrag.get('bezeichnung') or eintrag.get('id')}: "
                             f"Typ {typ or '?'} hat kein Chat-Modul -- uebersprungen")
                continue
            if eintrag.get("an") is False:
                continue
            c = gateway.GatewayOllama(
                anbieter=str(eintrag.get("id") or ""),
                label=str(eintrag.get("bezeichnung") or eintrag.get("id") or ""),
                typ=typ,
            )
            reg.register(c)
            anbieter.append(c)
            grund = c.why_unavailable()
            notes.append(f"{c.label} (ueber das Gateway): "
                         + (f"{c.host} ✓" if not grund else grund))
            if not grund and c.models():
                ms = c.models()
                notes.append(f"  Modelle: {', '.join(ms[:6])}" + (" …" if len(ms) > 6 else ""))
    else:
        # Ohne Gateway ist die Anbieterliste nicht lesbar. Der Vorgabe-Anbieter
        # bleibt **eingetragen und als nicht verfuegbar sichtbar** -- nur so
        # kann der Nutzer sehen, dass etwas eingerichtet ist (Regel 5n).
        unerreichbar = gateway.GatewayOllama()
        reg.register(unerreichbar)
        notes.append("Gateway: nicht erreichbar -- kein Anbieter verfuegbar.")
        notes.append("  (Der Dienst hat kein eigenes Netz; der Socket ist der eine Weg.)")
    if gateway.erreichbar() and not anbieter:
        notes.append("Kein Chat-Anbieter eingetragen (Modul \"Anbieter\").")

    return _claude(reg, notes)

def _claude(reg: Registry, notes: list[str]) -> tuple[Registry, list[str]]:
    """Claude, getrennt nach Zugang."""
    abo = ClaudeSubscriptionConnector()
    if abo.is_available():
        reg.register(abo)
        notes.append("Claude (Abo): eingerichtet ✓")
    else:
        notes.append(f"Claude (Abo): {abo.why_unavailable()}")

    api = ClaudeApiConnector()
    if api.is_available():
        reg.register(api)
        notes.append("Claude (API): eingerichtet ✓")
    else:
        notes.append(f"Claude (API): {api.why_unavailable()}")

    return reg, notes


def suggest(reg: Registry) -> dict[str, list[str]]:
    """Eine Zuordnung vorschlagen.

    Grundsatz: Für jede Aufgabe eine **Kette über Anbietergrenzen**. Ist
    Ollama weg, hilft ein zweites Ollama-Modell nicht — es muss auf einen
    anderen Anbieter ausgewichen werden können.
    """
    conns = reg.connectors()
    if not conns:
        return {}

    # Nach Kosten sortieren: kostenlos zuerst, abgerechnet zuletzt.
    by_cost = sorted(conns, key=lambda c: c.cost.rank)
    cheap = [c for c in by_cost if c.cost is not CostClass.METERED] or by_cost
    best = [c for c in conns if c.cost is not CostClass.FREE] or conns

    def chain(primary, rest, prefer) -> list[str]:
        """Kette aus Zielen bauen, ohne Doppelungen."""
        out, seen = [], set()
        for c in list(primary) + list(rest):
            if c.name in seen:
                continue
            seen.add(c.name)
            out.append(_target_for(c, prefer=prefer))
        return out

    plan: dict[str, list[str]] = {}

    # Gespräch: das größte verfügbare Modell, alles andere als Rückfall.
    plan["gespraech"] = chain(best, by_cost, "big")

    # Der Rest kommt mit einem kleinen Modell aus -- schneller und
    # billiger, und für Struktur einhalten reicht es (docs/PROVIDER.md).
    for task in CHEAP_TASKS:
        plan[task] = chain(cheap, by_cost, "small")

    return plan


#: Modelle, die für Chimera nicht in Frage kommen -- sie können kein
#: Gespräch führen, tauchen aber in Ollamas Liste auf.
_SKIP = ("embed", "ocr", "rerank", "-vision", "coder")


def _size_of(name: str) -> float:
    """Parameterzahl aus dem Namen schätzen, z. B. ``qwen3.8:27b`` → 27.

    Grob, aber es genügt: Wir wollen nur groß von klein unterscheiden.
    Unbekannt gilt als mittelgroß, damit nichts fälschlich ganz vorn oder
    ganz hinten landet.
    """
    import re
    m = re.search(r"[:\-](\d+(?:\.\d+)?)\s*b\b", name.lower())
    return float(m.group(1)) if m else 8.0


def _usable_models(conn) -> list[str]:
    return [m for m in conn.models()
            if not any(s in m.lower() for s in _SKIP)]


def _target_for(conn, *, prefer: str = "any") -> str:
    """Anbieter plus ein passendes Modell.

    ``prefer="big"`` für das Gespräch, ``"small"`` für Hintergrundarbeit.
    Nennt der Anbieter selbst eine Wahl (Gateway nach gemessenem ``tools``,
    DESIGN 5n „Das Modell kommt vom Server"), gilt **die** — die Zahl im
    Namen entscheidet nicht mehr. Ohne Wahl bleibt es bei der Voreinstellung
    des Anbieters; dann entscheidet der Anbieter selbst.
    """
    found = _usable_models(conn)
    gewaehlt = getattr(conn, "gewaehlt", None)
    if gewaehlt:
        return f"{conn.name}/{gewaehlt}"
    if found and prefer != "any":
        found.sort(key=_size_of, reverse=(prefer == "big"))
        return f"{conn.name}/{found[0]}"

    model = getattr(conn, "default_model", None) or (found[0] if found else None)
    return f"{conn.name}/{model}" if model else conn.name


def apply(reg: Registry, plan: dict[str, list[str]]) -> Registry:
    """Eine Zuordnung übernehmen."""
    for task, targets in plan.items():
        reg.assign(task, targets, strategy=Strategy.FALLBACK)
    return reg


def autoconfigure(*, probe_network: bool = True) -> tuple[Registry, list[str]]:
    """Alles zusammen: suchen, vorschlagen, übernehmen.

    Liefert die fertige Registry und das Protokoll. Ohne einen einzigen
    erreichbaren Anbieter bleibt die Registry leer — das ist kein Absturz,
    sondern eine Auskunft (Regel 5h: Chimera bleibt benutzbar).
    """
    reg, notes = build_registry(probe_network=probe_network)
    plan = suggest(reg)
    if plan:
        apply(reg, plan)
        notes.append("")
        notes.append("Vorschlag übernommen — jede Zeile ist änderbar:")
        for task, targets in plan.items():
            notes.append(f"  {task:<16} {' → '.join(targets)}")
    else:
        notes.append("")
        notes.append("Kein Sprachmodell erreichbar. Chimera läuft trotzdem:")
        notes.append("  Gesicht, Mischen und Variieren brauchen keines.")
        notes.append("  Zum Einrichten: OLLAMA_API_BASE, ANTHROPIC_API_KEY")
        notes.append("  oder Abo-Anmeldung über die Claude-CLI.")
    return reg, notes
