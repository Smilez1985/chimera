"""Wann ein Verlauf verdichtet werden muss.

Muster aus OpenMinis, nachgebaut. openclawgotchi macht das mit einer
festen Zahl (die letzten fünf Nachrichten wörtlich) — das ist bei einem
kleinen Fenster zu großzügig und bei einem großen Verschwendung.

Der eigentliche Lerneffekt steckt aber woanders: **Die Kapazität muss
gegen das Modell geprüft werden, das die Anfrage tatsächlich bedient.**
Bei OpenMinis lief das auseinander, wenn eine Gruppe auf ein anderes
Mitglied umgeroutet hatte — geprüft wurde gegen das falsche Fenster.

Chimera hat mit der Anbieter-Registry samt Rückfall (Regel 5a) exakt
dieselbe Konstellation: Fällt Ollama mit 32 K aus und das Abo mit 200 K
übernimmt, gelten andere Grenzen. Deshalb nimmt :func:`policy_for` den
Connector, nicht eine Zahl aus der Konfiguration.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    OK = "ok"
    OFFLOAD = "offload"      # Anhänge und lange Ergebnisse auslagern
    COMPACT = "compact"      # Verlauf zusammenfassen
    EXHAUSTED = "exhausted"  # nichts mehr zu holen — neu anfangen


@dataclass(frozen=True)
class Policy:
    """Schwellen für ein bestimmtes Kontextfenster."""

    window: int
    offload_at: int          # 0 = kein Auslagern
    compact_at: int          # 0 = kein Verdichten
    manual_compact: bool

    @classmethod
    def for_window(cls, window: int) -> "Policy":
        """Schwellen staffeln, statt eine feste Zahl zu nehmen.

        Die Reserve wächst mit dem Fenster: Bei 200 K ist eine einzelne
        Antwort samt Werkzeugergebnissen schnell 20 K groß, bei 8 K wäre
        dieselbe Reserve das halbe Fenster.
        """
        if window <= 0:
            return cls(0, 0, 0, False)
        if window < 32_000:
            # Zu klein zum Verdichten -- die Zusammenfassung selbst würde
            # einen nennenswerten Teil des Fensters belegen.
            return cls(window, 0, 0, False)
        if window < 64_000:
            # 32-64 K: verdichten UND auslagern bei Rest 10 K (17.12.2026).
            # Vorher stand hier compact_at = 0 ("nur Auslagern", Tabelle
            # docs/HERKUNFT.md 2.3) -- und Auslagern (Action.OFFLOAD) ist nicht
            # gebaut: der Loop ließ OFFLOAD fallen. Folge am 17.12.: auf einem
            # 32-K-Fenster (Ollama) wuchs der Verlauf bis 30.885 von 32.768
            # Token, nichts griff, und das Modell antwortete leer. Die
            # Verdichtung ist mechanisch (kein Modell) und machte aus 190
            # Nachrichten 1.777 Zeichen -- sie kostet hier fast nichts.
            return cls(window, window - 10_000, window - 10_000, True)
        if window < 128_000:
            return cls(window, window - 20_000, window - 10_000, True)
        return cls(window, window - 40_000, window - 20_000, True)

    def check(self, used: int) -> Action:
        if self.window <= 0:
            return Action.OK
        if self.compact_at and used >= self.compact_at:
            return Action.COMPACT
        if self.offload_at and used >= self.offload_at:
            return Action.OFFLOAD
        if used >= self.window * 0.95:
            # Kein Verdichten möglich und trotzdem voll: das muss gesagt
            # werden, statt die Anfrage scheitern zu lassen.
            return Action.EXHAUSTED
        return Action.OK


def policy_for(connector) -> Policy:
    """Die Schwellen des Anbieters, der gerade bedient.

    Nicht die aus der Konfiguration — sonst prüft man beim Rückfall gegen
    das falsche Fenster.
    """
    return Policy.for_window(getattr(connector, "context_window", 0) or 0)


def estimate_tokens(messages: list[dict]) -> int:
    """Grobe Schätzung der belegten Token.

    Absichtlich einfach: Ein echter Zähler bräuchte je Anbieter ein
    eigenes Verfahren, und für eine Schwelle genügt die Größenordnung.
    Drei Zeichen je Token (bis 17.12.2026: vier) plus ein Zuschlag je
    Nachricht für den Rollenkopf -- gemessen gegen Ollamas prompt_eval_count.
    """
    total = 0
    for m in messages:
        content = m.get("content") or ""
        if isinstance(content, list):      # Werkzeugergebnisse u. Ä.
            content = " ".join(str(c) for c in content)
        # 3 statt 4 Zeichen je Token (17.12.2026): mit 4 schätzte der Zähler
        # 21.327, wo Ollama 30.885 Prompt-Token meldete (Faktor 1,45) -- die
        # 95-%-Schwelle wurde nie erreicht und der Verlauf lief in das echte
        # Fenster. Deutscher Text ist dichter als 4 Zeichen/Token.
        total += len(str(content)) // 3 + 4
    return total
