"""LTSC — In-Context-Wörterbuch (verlustfreie Textkompression).

Papier „Kontext aus Chathistorie" (14.11.2026,
``analyse/2026-11-14-kontext-kompression.md``), **Stufe 1**; im DESIGN
bewertet als übernehmbar („Papier … bewertet", Abschnitt „Verdichten im
Lauf"). Stufe 2 des Papiers (Trägerwörter, LZMA über eine 65 536-Wörter-
Tabelle) ist dort **verworfen** — sie ist nur für ein Archiv verlustfrei und
ihre Zahlen sind unbelegt.

Die Idee: Wiederkehrende lange Phrasen (Systemregeln, Werkzeugnamen, Pfade,
Tabellen) stehen im Verlauf dutzendmal. Ein kleines Wörterbuch oben im
Prompt (``[1] = „…"``) erlaubt es, sie im Rest durch ``[1]`` zu ersetzen:
Der Originaltext bleibt in ``verlauf.jsonl`` (Regel 8d), das Modell liest
das Wörterbuch im selben Fenster mit („In-Context Dictionary-Learning") —
die Ersetzung ist umkehrbar, also **verlustfrei**.

Was hier steht, ist reine Rechnung ohne Zustand: kein Netz, kein Modell —
``tabelle_bauen``/``ersetzen``/``aufloesen``/``kopf``. Die Makros sind
``[N]`` mit Nummern, die im Text **nicht** schon vorkommen (sonst wäre die
Rückübersetzung mehrdeutig — eine Markdown-Fußnote ``[1]`` gibt es oft).
"""

from __future__ import annotations

import re
from collections import Counter

#: Ein Makro, wie es gesetzt wird: ``[w1]``, ``[w2]`` … — das ``w`` trennt
#: es von Markdown-Fußnoten ``[1]``, die im Verlauf vorkommen können.
#: Steht ``[w`` schon im Text, bleibt das Wörterbuch aus (keine Tabelle) —
#: eine mehrdeutige Rückübersetzung wäre schlimmer als keine Kompression.
PRAEFIX = "w"
_MAKRO = re.compile(r"\[w\d+\]")


def inhalt(m: dict) -> str:
    """Text einer Verlaufsnachricht (wie ``verdichten._inhalt``)."""
    c = m.get("content", "")
    if isinstance(c, list):
        return " ".join(str(x) for x in c)
    return str(c or "")


def _makro(i: int) -> str:
    return "[%s%d]" % (PRAEFIX, i)


def _verlaengern(texte: list[str], s: str, min_anzahl: int) -> str:
    """Kandidat nach rechts/links verlängern, solange er oft genug bleibt.

    Das Suchfenster ist ``min_laenge`` Zeichen; eine wiederkehrende Phrase
    ist länger. Verlängern nach rechts: das häufigste nächste Zeichen
    anhängen, solange dessen Anzahl >= ``min_anzahl`` ist. Danach nach links
    dasselbe (das Zeichen davor). Die Zählung nimmt ``str.count`` — die
    Phrase ist lang genug, dass Überlappungen nicht stören.
    """
    for richtung in ("rechts", "links"):
        while True:
            if richtung == "rechts":
                kand = Counter()
                for t in texte:
                    i = t.find(s)
                    while i != -1:
                        if i + len(s) < len(t):
                            kand[t[i + len(s)]] += 1
                        i = t.find(s, i + 1)
                if not kand:
                    break
                zeichen, anzahl = kand.most_common(1)[0]
                if anzahl < min_anzahl:
                    break
                s = s + zeichen
            else:
                kand = Counter()
                for t in texte:
                    i = t.find(s)
                    while i != -1:
                        if i > 0:
                            kand[t[i - 1]] += 1
                        i = t.find(s, i + 1)
                if not kand:
                    break
                zeichen, anzahl = kand.most_common(1)[0]
                if anzahl < min_anzahl:
                    break
                s = zeichen + s
    return s


def tabelle_bauen(texte: list[str], *, min_laenge: int = 24,
                  min_anzahl: int = 3, max_eintraege: int = 64,
                  min_gewinn: int = 24) -> list[str]:
    """Die Phrasen für das Wörterbuch, in der Reihenfolge ``1..N``.

    Gierig: Der Kandidat mit dem größten Gewinn (``anzahl * (länge - makro)``)
    zuerst; jede gefundene Phrase wird im Arbeitstext durch ihr Makro
    ersetzt, dann neu gezählt. Kandidaten, die ein Makro enthalten, fallen
    heraus (sonst wäre die Rückübersetzung mehrdeutig).

    Rückgabe: Liste von Phrasen (Index 0 ist ``[k]`` mit ``k`` = erste freie
    Nummer). Leere Liste, wenn nichts oft genug vorkommt.
    """
    arbeit = [str(t or "") for t in texte]
    if any(_MAKRO.search(t) for t in arbeit):
        return []                     # Makro-Form kommt im Text schon vor
    tabelle: list[str] = []
    nummer = 1
    for _ in range(max_eintraege):
        zaehl: Counter[str] = Counter()
        for t in arbeit:
            for i in range(0, len(t) - min_laenge + 1):
                s = t[i:i + min_laenge]
                if _MAKRO.search(s):
                    continue
                zaehl[s] += 1
        beste = ""
        bester_gewinn = 0
        for s, anzahl in zaehl.items():
            if anzahl < min_anzahl:
                continue
            gewinn = anzahl * (len(s) - len(_makro(nummer)))
            if gewinn > bester_gewinn:
                bester_gewinn = gewinn
                beste = s
        if bester_gewinn < min_gewinn:
            break
        beste = _verlaengern(arbeit, beste, min_anzahl)
        if _MAKRO.search(beste):
            break
        makro = _makro(nummer)
        # erst ersetzen, dann zaehlen: das Makro ist im Arbeitstext, die
        # Phrase steht nur noch in der Tabelle.
        arbeit = [t.replace(beste, makro) for t in arbeit]
        tabelle.append(beste)
        nummer += 1
    return tabelle


def makros(tabelle: list[str]) -> list[str]:
    """Die Makros zu einer Tabelle: ``[w1]``, ``[w2]`` …"""
    return [_makro(i) for i in range(1, len(tabelle) + 1)]


def ersetzen(text: str, tabelle: list[str]) -> str:
    """Ersetzt die Phrasen der Tabelle durch ihre Makros (längste zuerst)."""
    for i, ph in enumerate(tabelle, start=1):
        if ph:
            text = text.replace(ph, _makro(i))
    return text


def aufloesen(text: str, tabelle: list[str]) -> str:
    """Macht ``ersetzen`` rückgängig (verlustfreie Probe)."""
    for i in range(len(tabelle), 0, -1):
        ph = tabelle[i - 1]
        if ph:
            text = text.replace(_makro(i), ph)
    return text


def kopf(tabelle: list[str], *, titel: str = "Wörterbuch") -> str:
    """Der Wörterbuch-Text, der vorn im Prompt steht."""
    if not tabelle:
        return ""
    zeilen = [f"{titel} (In-Context, verlustfrei — Makros [wN] stehen für):"]
    for i, ph in enumerate(tabelle, start=1):
        zeilen.append("%s = «%s»" % (_makro(i), ph.replace("\n", "\\n")))
    return "\n".join(zeilen)


def verlauf_ersetzen(verlauf: list[dict], tabelle: list[str]) -> list[dict]:
    """Kopie des Verlaufs mit eingesetzten Makros (Original bleibt unberührt)."""
    out: list[dict] = []
    for m in verlauf:
        c = m.get("content")
        neu = dict(m)
        if isinstance(c, str):
            neu["content"] = ersetzen(c, tabelle)
        elif isinstance(c, list):
            neu["content"] = [ersetzen(str(x), tabelle) for x in c]
        out.append(neu)
    return out
