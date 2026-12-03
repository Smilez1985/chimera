"""Kostenpause: kostenpflichtige Anbieter ruhen im Nachtfenster.

Warum an dieser Stelle und nicht in der Oberflaeche: siehe ``docs/DESIGN.md``,
Abschnitt "Kostenpause: kostenpflichtige Anbieter ruhen im Nachtfenster".

Kurz: Eine Sperre in der Oberflaeche waere eine Bitte. Diese hier sitzt vor
dem ersten Anbieter-Aufruf in ``Registry.call`` und gilt auch dann, wenn ein
Mensch im Chat ausdruecklich ein kostenpflichtiges Modell waehlt.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Iterable

log = logging.getLogger(__name__)

#: Vorgabe: dieselben Zeiten, die der Waechter auf den Geraeten nutzt.
STANDARD_AKTIV = True
STANDARD_VON = "01:45"
STANDARD_BIS = "11:00"
#: ``datetime.isoweekday()``: 1 = Montag … 7 = Sonntag.
STANDARD_TAGE: tuple[int, ...] = (1, 2, 3, 4, 5)


def uhrzeit_minuten(wert) -> int | None:
    """``"HH:MM"`` → Minuten seit Mitternacht. Unbrauchbar → ``None``.

    Absichtlich streng: ``"1:45"``, ``"25:00"`` und ``"01:60"`` gelten nicht.
    Eine nachsichtige Lesung wuerde aus einem Tippfehler ein anderes Fenster
    machen, und das faellt niemandem auf.
    """
    text = str(wert if wert is not None else "").strip()
    if len(text) != 5 or text[2] != ":":
        return None
    stunde, minute = text[:2], text[3:]
    if not (stunde.isdigit() and minute.isdigit()):
        return None
    h, m = int(stunde), int(minute)
    if h > 23 or m > 59:
        return None
    return h * 60 + m


def tage_lesen(wert) -> tuple[int, ...] | None:
    """``[1,2,3,4,5]`` oder ``"1,2,3"`` → Tupel gepruefter Wochentage."""
    if wert is None:
        return None
    if isinstance(wert, str):
        teile: Iterable = [t for t in wert.replace(";", ",").split(",") if t.strip()]
    elif isinstance(wert, (list, tuple)):
        teile = wert
    else:
        return None
    out: list[int] = []
    for t in teile:
        try:
            n = int(str(t).strip())
        except (TypeError, ValueError):
            return None
        if not 1 <= n <= 7:
            return None
        if n not in out:
            out.append(n)
    return tuple(sorted(out)) if out else None


def im_fenster(jetzt: datetime, von: str, bis: str,
               tage: Iterable[int] = STANDARD_TAGE) -> bool:
    """Liegt ``jetzt`` im Pausenfenster?

    Ein Fenster ueber Mitternacht (``22:00``–``06:00``) wird richtig
    behandelt: der Teil nach Mitternacht gehoert zum **Vortag**. Ohne diese
    Unterscheidung waere ein Nachtfenster am Montagmorgen um 03:00 "nicht
    im Fenster", weil Montag erst ab 22:00 gilt — und die Pause haette ein
    Loch von acht Stunden.
    """
    a, b = uhrzeit_minuten(von), uhrzeit_minuten(bis)
    if a is None or b is None or a == b:
        # Gleiche Zeiten sind kein Fenster, sondern ein Fehler im Aufruf.
        return False
    erlaubte = {int(t) for t in tage}
    jetzt_min = jetzt.hour * 60 + jetzt.minute
    tag = jetzt.isoweekday()

    if a < b:                                   # innerhalb eines Tages
        return tag in erlaubte and a <= jetzt_min < b
    # ueber Mitternacht
    if jetzt_min >= a:
        return tag in erlaubte
    if jetzt_min < b:
        return ((tag - 2) % 7) + 1 in erlaubte   # Vortag
    return False


class Kostenpause:
    """Die Kostenpause und ihre Ablage (``config/kostenpause.json``).

    Lesen ist nachsichtig (fehlende oder kaputte Datei → Vorgaben, **mit
    Hinweis**), Schreiben ist streng. Ein stiller Rueckfall auf "aus" waere
    die gefaehrlichste Sorte Fehler: die Schutzregel schaltet sich selbst
    ab, wenn ihre Datei fehlt.
    """

    FELDER = ("aktiv", "von", "bis", "tage")

    def __init__(self, pfad, *, vorgabe: dict | None = None):
        self.pfad = Path(pfad)
        self._vorgabe = dict(vorgabe or {})
        self.hinweise: list[str] = []
        self._werte = self._aus_vorgabe()
        self.laden()

    # --- Lesen ---------------------------------------------------------

    def _aus_vorgabe(self) -> dict:
        v = self._vorgabe
        return {
            "aktiv": (v["aktiv"] if isinstance(v.get("aktiv"), bool)
                      else STANDARD_AKTIV),
            "von": uhrzeit_minuten(v.get("von")) is not None and v["von"]
                   or STANDARD_VON,
            "bis": uhrzeit_minuten(v.get("bis")) is not None and v["bis"]
                   or STANDARD_BIS,
            "tage": tage_lesen(v.get("tage")) or STANDARD_TAGE,
        }

    def laden(self) -> dict:
        """Die Datei lesen. Kaputt → Vorgaben **und** ein Hinweis."""
        self.hinweise = []
        if not self.pfad.is_file():
            self._werte = self._aus_vorgabe()
            return self._werte
        try:
            roh = json.loads(self.pfad.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.hinweise.append(f"Kostenpause unlesbar ({exc}) — Vorgabe gilt")
            self._werte = self._aus_vorgabe()
            return self._werte
        if not isinstance(roh, dict):
            self.hinweise.append("Kostenpause ist kein Objekt — Vorgabe gilt")
            self._werte = self._aus_vorgabe()
            return self._werte

        werte = self._aus_vorgabe()
        if "aktiv" in roh:
            if isinstance(roh["aktiv"], bool):
                werte["aktiv"] = roh["aktiv"]
            else:
                self.hinweise.append(
                    f"aktiv: {roh['aktiv']!r} ist kein Schalter — Vorgabe gilt")
        for feld, standard in (("von", STANDARD_VON), ("bis", STANDARD_BIS)):
            if feld not in roh:
                continue
            if uhrzeit_minuten(roh[feld]) is None:
                self.hinweise.append(
                    f"{feld}: {roh[feld]!r} ist keine Uhrzeit — Vorgabe {standard}")
            else:
                werte[feld] = str(roh[feld]).strip()
        if "tage" in roh:
            gelesen = tage_lesen(roh["tage"])
            if gelesen is None:
                self.hinweise.append(
                    f"tage: {roh['tage']!r} unbrauchbar — Vorgabe gilt")
            else:
                werte["tage"] = gelesen
        self._werte = werte
        return werte

    # --- Schreiben -----------------------------------------------------

    #: Was ein Aufrufer setzen darf. ``tage`` nimmt eine Liste oder "1,2,3".
    SETZBAR = ("aktiv", "von", "bis", "tage")

    def setzen(self, feld: str, wert) -> tuple[bool, str]:
        """Ein Feld setzen. Rückgabe: ``(ok, Meldung)``.

        Streng: ein ungültiger Wert ändert **nichts** und nennt den Grund.
        Ein stiller Rückfall auf die Vorgabe wäre die Fehlerklasse „es hat
        ja funktioniert" — der Nutzer glaubte dann, sein Wert gelte.
        """
        feld = str(feld or "").strip()
        if feld not in self.SETZBAR:
            return False, f"unbekanntes Feld {feld!r} — erlaubt: {', '.join(self.SETZBAR)}"

        if feld == "aktiv":
            if not isinstance(wert, bool):
                return False, f"aktiv muss wahr oder falsch sein, nicht {wert!r}"
            neu = bool(wert)
        elif feld in ("von", "bis"):
            if uhrzeit_minuten(wert) is None:
                return False, f"{feld}: {wert!r} ist keine Uhrzeit (erwartet HH:MM)"
            neu = str(wert).strip()
        else:                                     # tage
            neu = tage_lesen(wert)
            if neu is None:
                return False, f"tage: {wert!r} unbrauchbar (erwartet 1–7)"

        werte = dict(self._werte)
        werte[feld] = neu
        # Ein Fenster mit gleichen Zeiten ist keines: das wäre ein Schalter,
        # der nichts tut. Beide Richtungen prüfen, weil auch die Gegenprobe
        # (von auf den Wert von bis) den Fehler erzeugt.
        if werte["von"] == werte["bis"]:
            return False, ("von und bis sind gleich — das ergäbe kein Fenster")

        if not self._schreiben(werte):
            return False, f"{self.pfad} ist nicht schreibbar"
        self._werte = werte
        return True, f"{feld} gesetzt"

    def _schreiben(self, werte: dict) -> bool:
        """Atomar schreiben: erst daneben, dann umbenennen.

        Ein halb geschriebenes JSON wäre beim nächsten Start unlesbar — und
        dann gilt die Vorgabe, also „an", während der Nutzer „aus" wollte.
        """
        daten = {
            "aktiv": bool(werte["aktiv"]),
            "von": werte["von"],
            "bis": werte["bis"],
            "tage": list(werte["tage"]),
        }
        try:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            temp = self.pfad.with_suffix(self.pfad.suffix + ".neu")
            temp.write_text(json.dumps(daten, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
            temp.replace(self.pfad)
        except OSError as exc:
            log.warning("Kostenpause nicht schreibbar: %s", exc)
            return False
        return True

    def als_json(self) -> dict:
        """Was die Oberfläche anzeigt."""
        return {
            "aktiv": self.aktiv,
            "von": self.von,
            "bis": self.bis,
            "tage": list(self.tage),
            "fenster": self.fenster,
            "hinweise": list(self.hinweise),
        }

    # --- Auskunft ------------------------------------------------------

    @property
    def aktiv(self) -> bool:
        return bool(self._werte["aktiv"])

    @property
    def von(self) -> str:
        return self._werte["von"]

    @property
    def bis(self) -> str:
        return self._werte["bis"]

    @property
    def tage(self) -> tuple[int, ...]:
        return tuple(self._werte["tage"])

    @property
    def fenster(self) -> str:
        return f"{self.von}–{self.bis}"

    def pausiert(self, jetzt: datetime | None = None) -> bool:
        """Ruhen kostenpflichtige Anbieter gerade?"""
        if not self.aktiv:
            return False
        return im_fenster(jetzt or datetime.now(), self.von, self.bis, self.tage)

    def text(self, anbieter: Iterable[str] = ()) -> str:
        """Der Satz, den ein abgewiesener Aufruf zu lesen bekommt."""
        namen = ", ".join(sorted({str(a) for a in anbieter})) or "kostenpflichtige Anbieter"
        tag_text = self._tage_text()
        return (f"Kostenpause ({self.fenster}{tag_text}): {namen} ruhen. "
                "Ein Aufruf kostet beim Anbieter Geld und wird jetzt nicht "
                "abgesetzt. Abschalten in den Einstellungen („Kostenpause“).")

    def _tage_text(self) -> str:
        tage = self.tage
        if tage == (1, 2, 3, 4, 5):
            return ", Mo–Fr"
        if len(tage) == 7:
            return ", täglich"
        namen = {1: "Mo", 2: "Di", 3: "Mi", 4: "Do", 5: "Fr", 6: "Sa", 7: "So"}
        return ", " + ", ".join(namen[t] for t in tage if t in namen)
