"""Muster als **Daten**: Blinken, Atmen, SOS und das ganze Morsealphabet.

smilez, 26.11.2026: *„Display/led.py muss alle Farben kennen die diese Led
anzeigen kann! und alle denkbaren Muster. auch sos und das Morsealphabet"*.

**Warum Daten und nicht je Muster eine Funktion.** Die vorhandenen Muster
(``puls``, ``blink``, ``sos`` …) sind reine Funktionen — für ein halbes
Dutzend geht das. Für Morse nicht: 36 Zeichen wären 36 Zweige. Hier ist ein
Muster deshalb eine **Liste** aus Schritten ``(an_ms, aus_ms)``; Morse wird
aus einer Tabelle erzeugt. Ein neues Muster ist damit eine Zeile, kein Code.

**Zeitbasis** ist die Uhr des Aufrufers (Regel 7d): ``muster(name, t_ms,
farbe)`` rechnet nur, es wartet nicht und merkt sich nichts. Ein Muster endet
nach seiner Länge und bleibt dann dunkel — es läuft nicht endlos, wenn es
niemand abnimmt.

**Was die Hardware nicht kann, wird abgelehnt.** ``farben_pruefen`` sagt, ob
eine Farbe darstellbar ist (eine einfarbige LED kennt nur an/aus); ein
unbekanntes Muster wirft ``KeyError`` mit dem Namen — kein stiller Ersatz.
"""

from __future__ import annotations

from .led import Farbe, _skaliere

#: Ein Punkt in Millisekunden. Strich = 3 Einheiten, Pause im Zeichen = 1,
#: Pause zwischen Zeichen = 3, zwischen Wörtern = 7 (übliche Morsetafel).
EINHEIT_MS = 200

MORSE: dict[str, str] = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
}

#: Benannte Muster als Daten. ``(an_ms, aus_ms)`` je Schritt; die Summe ist
#: die Länge eines Durchgangs.
MUSTER: dict[str, tuple[tuple[int, int], ...]] = {
    "dauerlicht": ((10**6, 0),),
    "blinken": ((600, 600),) * 2,
    "blinken_langsam": ((1200, 1200),) * 2,
    "doppelblitz": ((120, 120), (120, 900)),
    "dreifachblitz": ((120, 120), (120, 120), (120, 900)),
    "atmen": ((1000, 500), (500, 500)),
    "lauflicht": ((200, 200),) * 6,
    # SOS ist Morse, nicht ein eigener Rhythmus: ein Zeichen, drei Striche,
    # ein Zeichen. Damit ist es nicht mehr nachbaubar — es IST der Code.
    "sos": None,  # type: ignore[assignment]  (unten gesetzt)
}


def morse(text: str, *, einheit_ms: int = EINHEIT_MS) -> tuple[tuple[int, int], ...]:
    """Morsezeichen in Schritte übersetzen. Unbekannte Zeichen werden gemeldet.

    Leerzeichen trennen Wörter (7 Einheiten). Ein Zeichen, das nicht in der
    Tafel steht, ist ein **Fehler** und kein Grund, es zu verschlucken —
    sonst sähe ein Tippfehler wie ein anderes Signal aus.
    """
    schritte: list[tuple[int, int]] = []
    wort_ende = 7 * einheit_ms
    zeichen_ende = 3 * einheit_ms
    woerter = str(text).upper().split()
    for wi, wort in enumerate(woerter):
        for bu in wort:
            if bu not in MORSE:
                raise KeyError(f"kein Morsezeichen für {bu!r}")
            for j, punkt in enumerate(MORSE[bu]):
                an = einheit_ms if punkt == "." else 3 * einheit_ms
                # Pause im Zeichen = 1 Einheit; nach dem letzten Punkt eines
                # Zeichens die Zeichenpause.
                aus = einheit_ms if j + 1 < len(MORSE[bu]) else zeichen_ende
                schritte.append((an, aus))
        # Wortende NUR zwischen zwei Woertern: die letzte Pause des letzten
        # Zeichens wird verlaengert. Nach dem letzten Wort bleibt es bei der
        # Zeichenpause (sonst haenge an jedem Einzelwort ein Wortabstand).
        if schritte and wi + 1 < len(woerter):
            an, _ = schritte[-1]
            schritte[-1] = (an, wort_ende)
    return tuple(schritte)


MUSTER["sos"] = morse("SOS")


def laenge_ms(name: str) -> int:
    """Wie lang ein Durchgang dieses Musters ist (ms)."""
    if name not in MUSTER:
        raise KeyError(f"unbekanntes Muster {name!r}")
    return sum(an + aus for an, aus in MUSTER[name])


def muster(name: str, t_ms: int, farbe: Farbe, *,
           min_faktor: float = 0.0) -> Farbe:
    """Die Farbe dieses Musters zur Zeit ``t_ms``.

    ``min_faktor`` > 0 lässt die Pausen nicht ganz dunkel werden (Atmen statt
    Blinken). Nach dem Ende eines Durchgangs beginnt er von vorn — die
    Laufzeit bestimmt der Aufrufer (``LedVerwalter``), nicht das Muster.
    """
    if name not in MUSTER:
        raise KeyError(f"unbekanntes Muster {name!r}")
    schritte = MUSTER[name]
    gesamt = sum(an + aus for an, aus in schritte)
    if gesamt <= 0:
        return farbe
    t = int(t_ms) % gesamt
    for an, aus in schritte:
        if t < an:
            return farbe
        t -= an
        if t < aus:
            return _skaliere(farbe, min_faktor if min_faktor > 0 else 0.0)
        t -= aus
    return _skaliere(farbe, min_faktor)


def farben_pruefen(farbe: Farbe, *, einfarbig: bool = False) -> tuple[bool, str]:
    """Ist diese Farbe auf der LED darstellbar? (ja, Grund)

    Eine einfarbige LED kennt nur an/aus — dort ist jede Farbe mit einem
    Kanal > 0 „an", und ein Farbwunsch wäre eine Lüge. Deshalb wird er
    abgelehnt und benannt, nicht still auf Weiß gezogen.
    """
    try:
        r, g, b = (int(farbe[0]), int(farbe[1]), int(farbe[2]))
    except (TypeError, ValueError, IndexError):
        return (False, f"{farbe!r} ist keine Farbe (r, g, b)")
    if not all(0 <= w <= 255 for w in (r, g, b)):
        return (False, f"({r}, {g}, {b}) liegt außerhalb von 0…255")
    if einfarbig:
        if (r, g, b) not in ((0, 0, 0), (255, 255, 255)):
            return (False, "einfarbige LED: nur an (255,255,255) oder aus")
    return (True, "")
