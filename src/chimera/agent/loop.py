"""Die Agent-Schleife: fragen, Werkzeuge benutzen, antworten.

Hier laufen die Teile zusammen. Der Ablauf je Umlauf:

    Kontext prüfen ── gegen das Modell, das WIRKLICH bedient
      ↓
    Modell fragen ── über die Aufgaben-Registry, mit Rückfall
      ↓
    Werkzeugaufruf? ── nein: fertig
      ↓
    reparieren + vorprüfen ── kaputtes JSON retten, Pflichtfelder
      ↓
    Schleife prüfen ── VOR der Ausführung
      ↓
    Sicherheitsschranke ── keine Shell, kein Ausbruch
      ↓
    ausführen, vermerken ── Ergebnis geht zurück ins Gespräch

**Zwei Wege, nativ zuerst** (DESIGN Regel „Aufrufe, nicht Text“, smilet 12.11.): Liefert der
Anbieter strukturierte Werkzeugaufrufe (``Reply.werkzeuge``), werden sie
ausgeführt und die Runde geht zurück ans Modell. Meldet er keine, wird wie
bisher ein ``TOOL: name {json}`` aus dem Text gelesen — das trägt Modelle
ohne Werkzeug-Schnittstelle. Der Textweg bleibt also Rückfall, nicht
Ersatz: zwei Wege gleichzeitig wären die Fehlerklasse aus 10g.
"""

from __future__ import annotations

import json
import logging
import re
import time as _t
from dataclasses import dataclass, field

# Der Import muss zur LAUFZEIT da sein: `isinstance(hist, Verlauf)` steht im
# Code, und `from __future__ import annotations` macht nur Annotationen zu
# Strings. (Der Test hat genau das gefunden: NameError.)
from ..ablage import Verlauf
from .context import Action, estimate_tokens, policy_for
from .loopguard import Config as GuardConfig
from .loopguard import Level, LoopGuard
from .preflight import PreflightError, preflight_notiert
from .tools import Toolbox
from .verdichten import schnittindex, verdichte
from . import woerterbuch

#: Wie viele native Aufrufe je Runde ausgeführt werden (DESIGN, Regel „Aufrufe, nicht Text“).
MAX_WERKZEUGE_JE_RUNDE = 3

#: Wie viele Umlaeufe ein Auftrag hoechstens bekommt (DESIGN, Muster 5 in
#: „Uebernommene Muster aus OpenMinis"). Acht waren zu wenig: 8 x 3 = 24
#: Werkzeugaufrufe, waehrend die Schleifenbremse erst ab 10 **gleichen**
#: Aufrufen warnt — die Sicherung konnte nie greifen, der Deckel begrenzte
#: die Arbeit. 30 gibt echter Arbeit Luft (Datei lesen, aendern, pruefen,
#: Dienst neu starten, nachsehen) und bleibt ueber der Warnschwelle.
#: OpenMinis faehrt 200; das ist auf einem 462-MB-Geraet an einem bezahlten
#: Modell eine Rechnung, kein Sicherheitsnetz.
MAX_UMLAEUFE = 30

#: Werkzeuge, die eine DATEI anfassen — sie zeigen den Zustand ``arbeitet``
#: (Gesicht WORK, die Tastatur). Alles andere ist ``werkzeug`` (Gesicht
#: TOOLS, Presslufthammer mit Gehörschutz).
#:
#: Bestellung smilez, 12.12.2026: *„Work (Keyboard) und tool_use
#: (Presslufthammer) sollten unterschiedliche Zustände sein … Work ist Dateien
#: lesen, Dateien bearbeiten, Ordner erstellen, Dateien erstellen etc …,
#: Tool_use sind skills, mcp, acp, etc."* Bis dahin meldete jeder Aufruf
#: ``arbeitet``, und das Presslufthammer-Gesicht wurde von keinem Zustand
#: benutzt.
#:
#: Die Liste ist absichtlich **kurz und geschlossen**: was hier nicht steht,
#: ist ein Werkzeug nach draußen (Befehl, Netz, SSH, Skill, MCP, ACP) und
#: bekommt den Presslufthammer. Ein neues Dateiwerkzeug muss hier eingetragen
#: werden — sonst zeigt es den falschen Ausdruck (im Zweifel lieber
#: ``werkzeug``: ein Dateizugriff, der als Werkzeug erscheint, ist harmlos,
#: ein Netzaufruf, der als Dateiarbeit erscheint, ist eine Lüge).
DATEI_WERKZEUGE = frozenset({"read_file", "write_file", "list_dir"})

#: Rechte-Schleife (smilez, 12.12.2026, am Geraet gemessen): Ein Turn lief von
#: Runde 14 bis 30, weil der Agent sein eigenes Zuhause mit `ls`/`find` suchte
#: und der Ausfuehrer dort keine Rechte hat -- jede Runde ein Fehlschlag, je
#: ~75 s Modellzeit. Ab dem dritten gleichen Fehlschlag bekommt das Modell
#: einen Hinweis, ab dem fuenften endet der Lauf mit benanntem Grund.
#:
#: Warum ZWEI Schwellen: Der Hinweis wirkt oft schon (das Modell wechselt das
#: Werkzeug). Ein sofortiger Abbruch naehme ihm die Chance, es besser zu
#: machen -- ein spaeterer verbrennt Runden, die niemand bezahlt haben will.
RECHT_HINWEIS_AB = 3
RECHT_ENDE_AB = 5

#: Woran ein Rechte-Fehlschlag erkannt wird. Nur Muster, die am Geraet
#: wirklich vorkamen (12.12.2026): `ls`/`find` sagen "Keine Berechtigung",
#: andere Werkzeuge "Permission denied", der Kernel "Operation not permitted",
#: und der Ausfuehrer meldet "Zugriff auf ... nicht moeglich".
RECHT_MARKER = ("Keine Berechtigung", "Permission denied",
                "Operation not permitted", "nicht möglich")

#: Was das Modell beim dritten Fehlschlag liest. Kurz, konkret, ohne Vorwurf.
RECHT_HINWEIS = (
    "Hinweis: Dein Ausfuehrer-Benutzer darf nur in deinen drei Baeumen lesen "
    "und schreiben (arbeit, gedaechtnis, skills). Alles andere -- /home, "
    "/opt, /proc -- gibt 'Keine Berechtigung'. Nimm fuer deine eigenen "
    "Dateien `list_dir` und `read_file` statt `ls`/`find`; die laufen im "
    "Dienst und duerfen das."
)

#: Zustand je Werkzeug — eine Stelle, damit Loop und Test nicht zwei
#: Wahrheiten haben.
def dauer_ms(seit: float, jetzt: float | None = None) -> int:
    """Gemessene Dauer in Millisekunden, mindestens 1 (21.12.2026).

    ``Step.dauer_ms == 0`` heisst "nicht gemessen". Ein sehr schneller
    Aufruf (z. B. ``list_dir`` in der CI: unter 0,5 ms) darf deshalb nicht
    als "nicht gemessen" durchgehen -- die erste Fassung schnitt mit
    ``int(... * 1000)`` auf 0 ab, und ein Test unter CI-Tempo wurde rot
    ("nativ: Dauer gemessen").
    """
    ende = _t.monotonic() if jetzt is None else jetzt
    return max(1, int(round((ende - seit) * 1000)))


def zustand_fuer(werkzeug: str) -> str:
    """``arbeitet`` für Dateiarbeit, ``werkzeug`` für alles andere."""
    return "arbeitet" if werkzeug in DATEI_WERKZEUGE else "werkzeug"

#: Was das Modell in der Wrap-up-Runde hoert. Sie bekommt **keine** Werkzeuge
#: (DESIGN, Muster 5): sonst endet ein erschoepfter Lauf mitten in einem
#: Aufruf, und der Nutzer liest „Ich komme hier nicht weiter." statt eines
#: Ergebnisses. Einmal je Auftrag, sie zaehlt nicht als weiterer Umlauf.
WRAPUP_AUFTRAG = """Deine Umläufe sind aufgebraucht. Du bekommst keine Werkzeuge mehr.
Schreibe jetzt zusammen, was du hast: was erledigt ist, was nicht, und was
der nächste Schritt wäre. Keine Werkzeugaufrufe, keine Entschuldigungen."""

log = logging.getLogger(__name__)

#: Wie viel von Argumenten und Ergebnis ins Protokoll geht. Das Protokoll
#: soll zeigen, *was* lief — es ist kein Verlaufsersatz (DESIGN 8d).
PROTO_OK = 120

def _kurz(text: str, grenze: int = PROTO_OK) -> str:
    """Einen Wert einzeilig und kurz fürs Protokoll (Zeilenumbrüche raus)."""
    s = " ".join(str(text or "").split())
    return s if len(s) <= grenze else s[:grenze] + " …"

#: Die Felder, die ein Anbieter-Verbrauch traegt. Alles andere wird nicht
#: gezaehlt -- ein unbekanntes Feld waere eine Zahl ohne Bedeutung.
VERBRAUCH_FELDER = ("eingabe", "ausgabe", "cache_neu", "cache_treffer", "denken")

def _verbrauch_addieren(summe: dict, meldung: dict) -> dict:
    """Verbrauch einer Runde auf die Summe des Auftrags addieren.

    Nur ganze Zahlen zaehlen; fehlt ein Feld, bleibt die Summe gleich (kein
    ``0`` vortaeuschen, Regel „nichts erfinden"). Ohne Meldung passiert
    nichts -- ein Anbieter, der keinen Verbrauch nennt, wird nicht geschaetzt.
    """
    if not isinstance(meldung, dict) or not meldung:
        return summe
    for feld in VERBRAUCH_FELDER:
        wert = meldung.get(feld)
        if isinstance(wert, bool) or not isinstance(wert, int):
            continue
        summe[feld] = summe.get(feld, 0) + wert
    return summe

def _args_kurz(args: dict | str) -> str:
    """Die Argumente eines Aufrufs fürs Protokoll."""
    if isinstance(args, dict):
        return "{" + ", ".join(f"{k}={_kurz(v, 40)!r}" for k, v in args.items()) + "}"
    return _kurz(args, 80)

#: So ruft das Modell ein Werkzeug auf. Bewusst schlicht, damit auch
#: kleine Modelle es treffen.
CALL_RE = re.compile(
    r"^\s*TOOL:\s*([a-z_]+)\s*(\{.*)$",
    re.MULTILINE | re.DOTALL,
)

#: Der **Fallback**, den Modelle von selbst erfinden: ein JSON-Objekt mit
#: ``name`` und ``arguments``, oft in einem Codeblock. Am Pi (15.11.2026,
#: 04:07) genau so gesehen::
#:
#:     ```json
#:     { "name": "set_face", "arguments": { "mood": "BONG" } }
#:     ```
#:
#: Das ist **kein** nativer Aufruf (keine ``tool_calls``), wurde deshalb
#: nicht ausgeführt und stand als Text in der Chatblase — die Antwort
#: behauptete eine Ausführung, die es nicht gab. Jetzt wird es erkannt und
#: als Rückfall ausgeführt; die Rüge im Protokoll bleibt (native Aufrufe
#: sind der Standard, nicht das Ziel-Schema im Fließtext).
TEXT_JSON_RE = re.compile(
    r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def textaufrufe(text: str, bekannt=None) -> list[dict]:
    """Werkzeugaufrufe, die das Modell **in den Text** geschrieben hat.

    Drei Formen: ``TOOL: name {json}``, ein Codeblock mit
    ``{"name": …, "arguments": {…}}`` und seit 15.11.2026 auch ein **nacktes**
    JSON-Objekt am Textanfang. Rückgabe ist eine Liste
    ``[{"name": …, "argumente": {…}}]``; was sich nicht als Aufruf lesen
    lässt, wird übergangen (kein Raten).

    ``bekannt`` ist die Menge der vorhandenen Werkzeugnamen. Sie entscheidet
    **nur** über die nackte Form: Ohne sie wäre jede Antwort, die mit einem
    JSON-Objekt beginnt (Beispiel, Datenstruktur), ein Werkzeugaufruf. Am Pi
    (15.11.2026, 05:00) schrieb das Modell den Aufruf ohne Codezaun — er
    wurde deshalb nicht erkannt und ging als Antwort an den Nutzer.
    """
    if not text:
        return []
    gefunden: list[dict] = []

    m = CALL_RE.search(text)
    if m:
        name, rest = m.group(1), m.group(2)
        argumente = _json_objekt(rest)
        if argumente is not None:
            gefunden.append({"name": name, "argumente": argumente})

    for treffer in TEXT_JSON_RE.finditer(text):
        roh = treffer.group(1)
        if not roh.strip():
            continue
        try:
            daten = json.loads(roh)
        except (ValueError, TypeError):
            continue
        eintrag = _als_aufruf(daten)
        if eintrag is not None and eintrag not in gefunden:
            gefunden.append(eintrag)

    # Nackte Form: ein JSON-Objekt am Textanfang — nur bei bekanntem Namen.
    if bekannt:
        nackt = _als_aufruf(_json_objekt(text))
        if (nackt is not None and nackt["name"] in bekannt
                and nackt not in gefunden):
            gefunden.append(nackt)
    return gefunden


def _als_aufruf(daten) -> dict | None:
    """Ein geparstes JSON-Objekt als Aufruf lesen — oder ``None``."""
    if not isinstance(daten, dict):
        return None
    name = daten.get("name") or daten.get("tool") or daten.get("werkzeug")
    if not isinstance(name, str) or not name.strip():
        return None
    argumente = daten.get("arguments", daten.get("argumente", {}))
    if isinstance(argumente, str):
        argumente = _json_objekt(argumente) or {}
    if not isinstance(argumente, dict):
        argumente = {}
    return {"name": name.strip(), "argumente": argumente}


def text_bereinigen(text: str, bekannt=None) -> str:
    """Den Text ohne die Aufrufe — damit kein JSON in der Antwort steht.

    ``bekannt`` muss dieselbe Menge sein wie bei :func:`textaufrufe`, sonst
    bleibt die nackte Form im Text stehen, obwohl sie ausgeführt wurde.
    """
    if not text:
        return ""
    rest = CALL_RE.sub("", TEXT_JSON_RE.sub("", text))
    if bekannt:
        nackt = _als_aufruf(_json_objekt(rest))
        if nackt is not None and nackt["name"] in bekannt:
            rest = _ohne_kopf(rest)
    return rest.strip()


def _ohne_kopf(text: str) -> str:
    """Den Text ab dem ersten vollständigen JSON-Objekt zurückgeben."""
    t = (text or "").strip()
    if not t.startswith("{"):
        return text
    tiefe = 0
    for i, zeichen in enumerate(t):
        if zeichen == "{":
            tiefe += 1
        elif zeichen == "}":
            tiefe -= 1
            if tiefe == 0:
                return t[i + 1:]
    return text


def _json_objekt(text: str) -> dict | None:
    """Das erste JSON-Objekt im Text, oder ``None``."""
    t = (text or "").strip()
    if not t.startswith("{"):
        return None
    tiefe = 0
    for i, zeichen in enumerate(t):
        if zeichen == "{":
            tiefe += 1
        elif zeichen == "}":
            tiefe -= 1
            if tiefe == 0:
                try:
                    wert = json.loads(t[:i + 1])
                except ValueError:
                    return None
                return wert if isinstance(wert, dict) else None
    return None

SYSTEM_TEMPLATE = """Du bist Chimera, ein Gerät mit einem Gesicht auf einem kleinen Bildschirm.

Du kannst Werkzeuge benutzen. Dafür schreibst du eine Zeile in genau dieser Form:

TOOL: name {"feld": "wert"}

Danach hörst du auf zu schreiben und wartest auf das Ergebnis. Pro Antwort
höchstens ein Werkzeugaufruf. Wenn du kein Werkzeug brauchst, antworte
einfach normal.

Verfügbare Werkzeuge:
{tools}

Halte dich kurz. Du läufst auf einem kleinen Gerät, und deine Antworten
werden vorgelesen."""

#: Der Prompt fuer den **nativen** Weg (smilez, 15.11.2026). Hier steht
#: bewusst **keine** Werkzeugliste und **keine** Aufrufsyntax als Text:
#: Die Werkzeuge gehen als Schnittstelle mit (`tools` im Anfragerumpf), das
#: Modell triggert sie nur, die Arbeit macht der Harness. Zwei Gruende:
#: Erstens kostet eine zweite Beschreibung Tokens in jeder Anfrage — und
#: zwar in jeder Runde. Zweitens war der Textweg die Quelle eines echten
#: Fehlers: ein `TOOL:` im Text ist keine Werkzeugnachricht, DeepSeek
#: lehnte den Verlauf mit HTTP 422 ab (am Pi gemessen, 15.11.2026).
SYSTEM_TEMPLATE_NATIV = """Du bist Chimera, ein Gerät mit einem Gesicht auf einem kleinen Bildschirm.

Du hast Werkzeuge. Sie sind dir als Schnittstelle hinterlegt und werden
aufgerufen, nicht geschrieben: Rufe ein Werkzeug über die Werkzeugschnitt-
stelle auf (tool call). Schreibe einen Aufruf NIE als Text in die Antwort
(kein "TOOL: …") — Text dort wird nicht ausgeführt, kostet nur Platz und
ist ein Fehler.

Rufe ein Werkzeug nur, wenn du es wirklich brauchst. Ohne Werkzeug
antwortest du einfach normal.

Halte dich kurz. Du läufst auf einem kleinen Gerät, und deine Antworten
werden vorgelesen."""

#: Der Prompt fuer den **Textweg** — nur fuer Anbieter ohne
#: Werkzeug-Schnittstelle. Er ist der Rueckfall, nicht der Normalfall.
SYSTEM_TEMPLATE = """Du bist Chimera, ein Gerät mit einem Gesicht auf einem kleinen Bildschirm.

Du kannst Werkzeuge benutzen. Dafür schreibst du eine Zeile in genau dieser Form:

TOOL: name {"feld": "wert"}

Danach hörst du auf zu schreiben und wartest auf das Ergebnis. Pro Antwort
höchstens ein Werkzeugaufruf. Wenn du kein Werkzeug brauchst, antworte
einfach normal.

Verfügbare Werkzeuge:
{tools}

Halte dich kurz. Du läufst auf einem kleinen Gerät, und deine Antworten
werden vorgelesen."""

#: Was das Modell hört, wenn es trotz Schnittstelle einen Textaufruf
#: schreibt **und der Harness ihn ausführt**. Ohne Ruege wiederholte es den
#: Fehler bis zum Ende der Umlaeufe.
RUEGE_AUSGEFUEHRT = """Du hast einen Werkzeugaufruf als TEXT geschrieben. Er wurde diesmal ausgeführt,
aber das ist der Ausnahmefall. Werkzeuge laufen über die Werkzeugschnittstelle
(tool call), nicht über Text. Antworte erneut und nutze dabei die Schnittstelle."""

#: Der alte Satz, für den Fall, dass wirklich **nichts** lief. Bis 15.11.2026
#: stand er auch beim ausgeführten Rückfall — damit log der Harness ueber den
#: eigenen Code, und das Modell lernte, ihm zu misstrauen (smilez).
RUEGE_NICHT_AUSGEFUEHRT = """Du hast einen Werkzeugaufruf als TEXT geschrieben. Er wurde NICHT ausgeführt.
Werkzeuge laufen über die Werkzeugschnittstelle (tool call), nicht über Text.
Antworte erneut — mit einem echten Werkzeugaufruf oder mit deiner Antwort."""

#: Rückwaertsvertraeglich fuer Aufrufer, die den alten Namen nutzen: er meint
#: den Fall "nicht ausgefuehrt" (so stand es im Text).
RUEGE_TEXT_AUFTRAG = RUEGE_NICHT_AUSGEFUEHRT

#: Was der Nutzer hoert, wenn das Modell auch nach der Ruege nur einen
#: Textaufruf schreibt. Die Behauptung "ich habe X getan" waere gelogen.
NICHT_AUSGEFUEHRT = ("Ich wollte gerade ein Werkzeug benutzen, aber der Aufruf "
                     "kam nicht über die Werkzeugschnittstelle — es wurde "
                     "nichts ausgeführt.")

#: Der feste Teil der Gesichtsanweisung (smilez, 14.11.2026). Er gehört zum
#: **stabilen** Anfang des Prompts: gleiche Werkzeuge, gleiche Reihenfolge,
#: damit der Cache trifft (DESIGN 5q). Der **aktive** Ausdruck steht
#: ausdrücklich NICHT hier -- ein wechselnder Wert im Systemprompt macht
#: jeden Cache ungültig -- sondern als letzte Zeile der neuen Nachricht.
GESICHT_TEMPLATE = """

Dein Gesicht:
Du hast ein Gesicht auf einem kleinen Display. Führe es bei jeder Antwort
bewusst — es ist der einzige Teil von dir, den man sieht.
- Kürzester Weg: set_face <NAME>. Mischen geht mit A+B, gewichten mit A+B:0.3.
- Nur bei einer Änderung: zeigt das Gesicht den Ausdruck schon, ist set_face
  unnötig. Einen neuen Ausdruck (mood_anlegen) nur, wenn keiner der
  vorhandenen passt — nicht jeder Turn braucht einen.
- Namen finden: moods (optional mit "suche"). Eigenen löschen:
  mood_entfernen.
- "active=mood_…" am Ende der Nachricht ist der Ausdruck, der gerade zu
  sehen ist. Er ist der Stand vor deiner Antwort, keine Frage an dich."""

#: Was das Modell darüber wissen muss, dass es sich selbst nachsehen kann
#: (Befund smilez, 16.11.2026). Bewusst **drei Zeilen** und keine Liste:
#: Der Inhalt kommt auf Abruf über das Werkzeug ``selbst`` — eine Aufzählung
#: im Prompt würde in jeder Runde mitbezahlt und nach dem nächsten Commit
#: falsch sein (Regel 5q).
SELBST_TEMPLATE = """

Über dich selbst:
Was Chimera schon kann und was noch fehlt, steht nicht in diesem Prompt,
sondern in der Selbstauskunft — rufe dafür `selbst` auf. Tue das, bevor du
Verbesserungen vorschlägst oder behauptest, etwas fehle: Was dort unter
"Schon gebaut" steht, ist gebaut, und ein Vorschlag dafür ist ein Fehler.
Was dort unter "Offen" steht, steht in der Roadmap — wenn du davon etwas
vorschlägst, sage, dass es schon geplant ist.
Einen Mangel behauptest du nur, was du selbst gemessen hast: CHANGELOG und
Roadmap sind Absichten von damals, kein Zustand von jetzt.
Deine Dateien siehst du mit `list_dir` und `read_file`; `ls` und `find`
laufen unter einem anderen Benutzer und bekommen dort keine Rechte."""


@dataclass
class Step:
    """Was in einem Umlauf passiert ist — fürs Protokoll."""

    kind: str                  # "text", "tool", "blocked", "error"
    detail: str = ""
    tool: str | None = None
    #: Wie lange ein Werkzeugaufruf dauerte, in Millisekunden (21.12.2026).
    #: 0 heißt: nicht gemessen. Für die ausklappbare Zeile im Web-Chat.
    dauer_ms: int = 0
    #: Welcher Weg: "nativ" (tool_calls des Modells) oder "text" (Rückfall:
    #: das Modell schrieb den Aufruf als JSON). "" heißt unbekannt.
    weg: str = ""


@dataclass
class Result:
    text: str
    steps: list[Step] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    fell_back: bool = False
    tool_calls: int = 0
    #: Was dieser Auftrag laut Anbietern gekostet hat (Summe aller Runden,
    #: DESIGN „Verbrauch" 15.11.2026). Leer heißt: niemand hat es gesagt.
    verbrauch: dict = field(default_factory=dict)
    #: Denktext des Modells, sofern der Anbieter ihn liefert (smilez,
    #: 12.12.2026: „optional sehen, was die KI denkt"). Der Web-Chat zeigt ihn
    #: zugeklappt; am Panel erscheint er nie.
    gedacht: str = ""


class Agent:
    """Ein Auftrag, ein Gespräch, ein Zustand."""

    def __init__(self, registry, toolbox: Toolbox, *, task: str = "gespraech",
                 max_turns: int = MAX_UMLAEUFE, guard: GuardConfig | None = None,
                 on_state=None, skills=None, memory=None):
        self.registry = registry
        self.tools = toolbox
        self.task = task
        self.max_turns = max_turns
        #: Werkzeugschemas mitschicken? Aus, wenn das Modell sie nicht kann
        #: (fehlt noch: Entscheidung aus dem gemessenen `tools`, ROADMAP Regel „Aufrufe, nicht Text“).
        self._nativ = True
        # Zwei Formen, eine Absicht: ohne Ablage eine Liste, mit Ablage ein
        # `Verlauf` (list-Unterklasse mit `zeilenbereich`/`verdichten`).
        # Die Union macht das sichtbar -- vorher stand hier nur `list[dict]`,
        # und der Code prueft daneben `hasattr`.
        self.history: "Verlauf | list[dict]" = []
        #: In-Context-Wörterbuch (LTSC, verlustfrei) — gebaut vom Befehl
        #: /compact (`verdichten_jetzt`); leer heisst: keine Ersetzung.
        self.woerterbuch: list[str] = []
        #: Rückruf für den Zustand — damit das Gesicht zeigt, was läuft.
        self.on_state = on_state
        #: Letzter Fortschritt der Schleife (monotone Uhr, 21.12.2026):
        #: jeder Zustandswechsel (Runde, Werkzeug, Text) setzt ihn. Die
        #: Zustands-Frist in `app.zustand_takt` prueft daran, ob ein Zustand
        #: haengengeblieben ist (Auftrag smilez, Noisy-Recon: „Ein haengender
        #: Zustand hat keine Frist"). `None` heisst: noch nichts gemeldet.
        self._fortschritt: float | None = None
        self.skills = skills
        self.memory = memory

        from .preflight import ToolSpec

        # Die Selbstauskunft ist **immer** da (Befund smilez, 16.11.2026):
        # Im Web-Chat nach Verbesserungen gefragt, schlug das Modell vier
        # Punkte vor, die seit Tagen gebaut waren — es konnte sie nicht
        # kennen, denn der Systemprompt sagt ihm nur, dass es ein Gerät mit
        # einem Gesicht ist. Ein Absatz im Prompt wäre nach 5q ein
        # Cache-Brecher und würde mit jeder Änderung veralten; als Werkzeug
        # geholt kostet die Auskunft nur, wenn danach gefragt wird.
        toolbox.add(ToolSpec(
            "selbst",
            "Was Chimera ist und kann: Fassung, Werkzeuge, Freigabemodus, "
            "Zahl der Gesichtsausdruecke, offene Tueren — und was laut "
            "CHANGELOG schon gebaut bzw. laut ROADMAP noch offen ist. "
            "Vor jedem Verbesserungsvorschlag aufrufen.",
            {},
            (),
        ), self._selbst)

        # Skills als Werkzeug anmelden, wenn welche da sind. Ein Katalog
        # ohne Abrufmöglichkeit wäre ein offenes Ende (Regel 10h).
        if skills is not None:
            toolbox.add(ToolSpec(
                "read_skill",
                "Die Anleitung zu einem Skill lesen, bevor du ihn benutzt.",
                {"name": "Name des Skills"},
                ("name",),
            ), self._read_skill)

        # Erst hier: die Vorprüfung muss **alle** Werkzeuge kennen, auch die
        # nachträglich angemeldeten (sonst gilt `selbst` als unbekannt).
        self.guard = LoopGuard(guard, known_tools=toolbox.names())

    # --- Selbstauskunft ---------------------------------------------------

    def _selbst(self) -> str:
        """Version, Werkzeuge, Freigaben, Türen, gebaut und offen.

        Alles, was hier hineingeht, wird **gemessen**: die Werkzeugliste aus
        der Toolbox, der Freigabemodus vom Gateway, das Gedächtnis aus den
        Dateien, „gebaut"/„offen" aus CHANGELOG und ROADMAP. Was sich nicht
        messen lässt, steht als „nicht messbar" da — nie als Vermutung.
        """
        from . import selbstbild

        gesicht = getattr(self.tools, "face", None)
        moods = getattr(gesicht, "moods", None)
        return selbstbild.text(
            werkzeuge=self.tools.names(),
            ausdruecke=len(moods) if moods is not None else None,
            freigabe=self._freigabe(),
            tueren=self._tueren(),
            skills=len(self.skills.usable()) if self.skills is not None else None,
            gedaechtnis=getattr(self.memory, "root", None),
        )

    def _freigabe(self) -> str:
        """Der Freigabemodus je Werkzeug — über das Gateway, wie alles andere."""
        from ..provider import gateway

        try:
            a = gateway.anfragen({"op": "freigabe_lesen"})
        except Exception as exc:
            return "nicht messbar (%s)" % type(exc).__name__
        if not a.get("ok"):
            grund = (a.get("fehler") or {}).get("text") or "ohne Grund"
            return "nicht messbar (%s)" % grund
        werkzeuge = (a.get("freigaben") or {}).get("werkzeuge") or {}
        teile = []
        for name in sorted(werkzeuge):
            e = werkzeuge[name] or {}
            modus = e.get("modus") or "?"
            ziele = len(e.get("positiv") or [])
            teile.append(f"{name}={modus}" + (f" ({ziele} Ziel(e))" if modus == "positivliste" else ""))
        return ", ".join(teile) if teile else "keine Angaben"

    def _tueren(self) -> list[str]:
        """Welche Türen offen sind. Die Web-Tür gibt es immer."""
        from ..provider import gateway

        tueren = ["web"]
        try:
            a = gateway.anfragen({"op": "status"})
        except Exception:
            return tueren + ["Telegram: nicht messbar"]
        if a.get("telegram") == "an":
            tueren.append("telegram")
        return tueren

    def _read_skill(self, name: str) -> str:
        sk = self.skills.get(name) if self.skills else None
        if sk is None:
            verf = ", ".join(s.name for s in self.skills.usable()) if self.skills else ""
            return f"Skill {name!r} gibt es nicht. Verfügbar: {verf}"
        if not sk.usable:
            return f"Skill {sk.name} ist hier nicht nutzbar: {sk.reason}"
        return sk.read()

    # --- Hilfen -----------------------------------------------------------

    def _system(self) -> str:
        if self._nativ:
            # Die Werkzeuge gehen als Schnittstelle mit; eine zweite
            # Aufzaehlung im Prompt kostete Tokens in jeder Runde und lehrte
            # den Textweg, der nicht mehr ausgefuehrt wird (15.11.2026).
            text = SYSTEM_TEMPLATE_NATIV
        else:
            lines = []
            for spec in self.tools.specs():
                args = ", ".join(spec.params) or "keine"
                lines.append(f"- {spec.name}({args}): {spec.description}")
            text = SYSTEM_TEMPLATE.replace("{tools}", "\n".join(lines))

        # Die Anweisung, das Gesicht zu führen, gehört nur hinein, wenn es
        # eines gibt — ein Gerät ohne Anzeige hätte sonst ein Werkzeug, das
        # immer "Keine Anzeige angeschlossen" antwortet (Regel 8a).
        if getattr(self.tools, "face", None) is not None:
            text += GESICHT_TEMPLATE

        # Die Selbstauskunft gilt für jede Tür: das Modell soll wissen, dass
        # es nachsehen kann, statt zu raten.
        text += SELBST_TEMPLATE

        if self.skills is not None:
            cat = self.skills.catalog()
            if cat:
                text += ("\n\nSkills (Anleitungen, mit read_skill abrufbar):\n"
                         + cat)

        if self.memory is not None:
            ctx = self.memory.context()
            if ctx:
                text += "\n\n" + ctx

        return text

    def _gesicht_hinweis(self) -> str:
        """Der Laufzeitstand als **eigene Systemmeldung** (smilez, 16.11.2026).

        Bis heute hing er am Nutzertext (``prompt\\n\\n[Gesicht: …]``). Das
        machte den gespeicherten Prompt zu einer Mischung aus Frage und
        Beiwerk: Die Oberfläche musste ihn wieder zerlegen, und ein
        Verlaufsfenster zeigte dem Modell den Ausdruck als Teil der
        Nutzernachricht. Jetzt steht er als eigene Nachricht mit
        ``role: system`` hinter der Frage — gemessen am 16.11. nimmt DeepSeek
        Systemnachrichten vor **und** nach der Nutzernachricht an.

        Nicht in den Systemprompt: Der Ausdruck wechselt mit jeder Antwort,
        der Prompt ist der Cache-empfindliche Teil (DESIGN 5q). Der Verlauf
        wird nur angehängt.

        Die Kurzform nennt den Ausdruck so, wie das Modell ihn wieder setzen
        kann: ``active=mood_idle``. Leer, wenn es kein Gesicht gibt.
        """
        gesicht = getattr(self.tools, "face", None)
        if gesicht is None:
            return ""
        name = str(getattr(getattr(gesicht, "state", None), "mood_name", "") or "")
        kurz = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
        return f"[Gesicht: active=mood_{kurz or 'unbekannt'}]"

    def _state(self, what: str) -> None:
        # Ein Zustandswechsel IST Fortschritt (21.12.2026): die Frist in
        # `app.zustand_takt` misst daran, wann die Schleife zuletzt gelebt hat.
        self._fortschritt = _t.monotonic()
        if self.on_state:
            try:
                self.on_state(what)
            except Exception as exc:       # das Gesicht darf nie stören
                log.debug("Zustandsmeldung fehlgeschlagen: %s", exc)

    def _recht_buchen(self, name: str, out: str, steps: list[Step]) -> None:
        """Einen Werkzeugausgang auf Rechte-Fehlschlag pruefen und zaehlen.

        Zaehlt **in Folge** und **je Werkzeug**: ein gelungener Aufruf setzt
        zurueck, ein anderer Werkzeugname ebenso. So trifft es die Schleife
        ("immer wieder dasselbe verbotene Ziel") und nicht echte Arbeit, die
        gelegentlich an eine geschuetzte Datei stoesst.
        """
        if not any(m in out for m in RECHT_MARKER):
            self._recht_tool = ""
            self._recht_n = 0
            return
        if name != self._recht_tool:
            self._recht_tool = name
            self._recht_n = 0
        self._recht_n += 1
        if self._recht_n == RECHT_HINWEIS_AB:
            steps.append(Step("warn", "fehlendes Recht wiederholt", name))
            self.history.append({"role": "user", "content": RECHT_HINWEIS})
        if self._recht_n >= RECHT_ENDE_AB:
            self._recht_ende = (
                f"Ich habe abgebrochen: {name} ist {self._recht_n}-mal in "
                "Folge am fehlenden Recht gescheitert. Mit dem Werkzeug komme "
                "ich dort nicht heran -- es braucht einen anderen Weg oder "
                "eine Entscheidung von dir.")

    def _recht_stopp(self, steps: list[Step]) -> bool:
        """Hat die Rechte-Schleife den Lauf beendet?"""
        if not self._recht_ende:
            return False
        steps.append(Step("error", "abgebrochen: fehlendes Recht"))
        return True

    def _belegte_tokens(self, system: str = "") -> int:
        """Geschätzte Tokens dessen, was beim nächsten Aufruf mitgeht.

        Verlauf **plus** Systemtext und (im nativen Modus) die Werkzeug-
        schemas — die gehen bei jedem Turn mit und fehlten bis 20.12.2026 in
        ``_check_context`` (dort stand nur ``estimate_tokens(self.history)``).
        Am 17.12. am Pi gemessen: 30.885 echte Prompt-Token bei Ollama gegen
        27.914 für den Verlauf allein.
        """
        n = estimate_tokens(self.history)
        if system:
            n += estimate_tokens([{"role": "system", "content": system}])
        if getattr(self, "_nativ", False):
            try:
                n += len(json.dumps(self.tools.schemas(), ensure_ascii=False)) // 3
            except Exception:                    # noqa: BLE001 — Schwelle, kein Abbruch
                pass
        return n

    def _check_context(self, conn, system: str = "") -> Action:
        pol = policy_for(conn)
        used = self._belegte_tokens(system)
        return pol.check(used)

    # --- der Lauf ---------------------------------------------------------

    def run(self, prompt: str, *, anbieter: str = "", modell: str = "",
            denken: str = "", kanal: str = "",
            dateien: list[tuple[str, str]] | None = None) -> Result:
        """Ein Auftrag. Jede Antwort endet mit ``wartet`` (DESIGN: Regel „Sprechgesicht“) -- auch
        bei einem Fehler, sonst bleibt das Gesicht auf dem letzten Ausdruck
        stehen.

        ``anbieter``/``modell``/``denken`` sind die ausdrueckliche Wahl einer
        Tuer (Web, Telegram, CLI). Sie gilt nur fuer diesen Auftrag und
        **ohne** Rueckfall auf einen anderen Anbieter: Wer DeepSeek waehlt,
        will nicht stillschweigend Ollama bekommen (DESIGN, Modellwahl).

        ``kanal`` ist der Hinweis der Tuer (``Channel.hint()``). Er geht als
        **eigene Systemmeldung** in den Verlauf, nicht in den Prompt-Text
        (smilez, 16.11.2026: „Kanal im prompt, aber nicht als prompt Text,
        sondern als Systemmeldung").
        """
        # Rechte-Schleife: Zaehler je Auftrag zuruecksetzen (smilez, 12.12.2026)
        self._recht_tool = ""
        self._recht_n = 0
        self._recht_ende = ""
        try:
            r = self._run(prompt, anbieter=anbieter, modell=modell,
                          denken=denken, kanal=kanal)
            # Denktext an das Ergebnis haengen (Web-Chat zeigt ihn zugeklappt,
            # das Panel nie -- Entscheidung smilez, 12.12.2026).
            r.gedacht = getattr(self, "_gedacht", "")
            return r
        finally:
            self._state("wartet")

    def _run(self, prompt: str, *, anbieter: str = "", modell: str = "",
             denken: str = "", kanal: str = "",
             dateien: list[tuple[str, str]] | None = None) -> Result:
        self.guard.reset()
        steps: list[Step] = []
        system = self._system()
        self.history.append({"role": "user", "content": prompt})
        # Der Kanalhinweis und der Gesichtsausdruck stehen **hinter** der
        # Frage, als eigene Systemmeldungen (16.11.2026). `_quelle` ist nur
        # fuer die Ablage bestimmt und wird dort wieder entfernt -- sonst
        # ginge ein fremdes Feld an die Anbieter-API.
        if kanal:
            self.history.append({"role": "system", "content": kanal,
                                 "_quelle": "kanal"})
        # Mit @ genannte Dateien (20.12.2026): ihr Inhalt geht als eigene
        # Systemmeldung mit, nicht in den Text des Nutzers -- der Verlauf
        # zeigt, was der Nutzer geschrieben hat. Die `_quelle` blendet sie
        # in der Oberfläche wie den Kanalhinweis behandeln (Systemtext).
        for pfad, inhalt in (dateien or ()):
            self.history.append({"role": "system",
                                 "content": f"[Datei @{pfad}]\n{inhalt}",
                                 "_quelle": "datei"})
        gesicht = self._gesicht_hinweis()
        if gesicht:
            self.history.append({"role": "system", "content": gesicht,
                                 "_quelle": "gesicht"})

        provider = model = ""
        fell_back = False
        text = ""
        # Denktext sammeln (nur zum ANZEIGEN; das Zurueckschicken an DeepSeek
        # macht der Verlauf selbst). Auf self, damit JEDER Rueckweg ihn traegt.
        self._gedacht = ""
        geruegt = False          # ein Textaufruf wird einmal geruegt, nicht oefter
        # Was dieser Auftrag gekostet hat: je Runde addiert (DESIGN
        # „Verbrauch" 15.11.2026). Leere Meldung des Anbieters zaehlt nicht.
        kosten: dict = {}

        for turn in range(self.max_turns):
            self._state("denkt")

            targets = self.registry.resolve(self.task)
            if targets:
                _conn = targets[0][0]
                _pol = policy_for(_conn)
                action = self._check_context(_conn, system)
                if action is Action.COMPACT:
                    self._compact()
                    steps.append(Step("compact", "Verlauf verdichtet"))
                    # Nach dem Verdichten noch einmal messen (smilez,
                    # 20.12.2026: „bei 100 % soll das Verdichten erzwungen
                    # werden, damit es nicht zum Overflow kommt"). Half es
                    # nichts — Verlauf zu kurz (`_compact` steigt bei <= 6
                    # Nachrichten aus) oder eine einzelne Nachricht ist
                    # größer als das Fenster —, wird gesagt und nicht
                    # gesendet: eine Anfrage über das Fenster ist ein Fehler
                    # des Modells, kein Auftrag.
                    action = self._check_context(_conn, system)
                    if action is Action.COMPACT:
                        action = Action.EXHAUSTED
                elif action is Action.OFFLOAD:
                    n_aus = self._offload(_pol.offload_at)
                    if n_aus:
                        steps.append(Step("offload", "%d Ergebnisse ausgelagert" % n_aus))
                if action is Action.EXHAUSTED:
                    steps.append(Step("error", "Kontext voll"))
                    _used = self._belegte_tokens(system)
                    return Result(
                        "Mein Gedächtnis für dieses Gespräch ist voll "
                        f"(~{_used} von {_pol.window} Token). "
                        "Fang bitte ein neues an.",
                        steps, provider, model, fell_back, self.guard.calls)

            # Die Wahl jeder Runde neu: sie gilt fuer den ganzen Auftrag.
            wahl = f"{anbieter}/{modell}" if anbieter and modell else (anbieter or "")
            # Sichtbar machen, wann eine Runde beginnt: Ein Turn, der nach der
            # Werkzeugausfuehrung verstummt, ist sonst nicht zu deuten
            # (Fund 15.11.2026: Runde 2 sandte nichts, das Protokoll sagte
            # nur "Runde 1").
            log.info("Runde %d: Anfrage an %s (%d Nachrichten im Verlauf)",
                     turn + 1, wahl or "die eingetragene Wahl", len(self.history))
            system_w, verlauf_w = self.mit_woerterbuch(system, self.history)
            reply = self.registry.call(
                self.task, "", verlauf_w, system_w,
                bevorzugt=wahl or None,
                **({"werkzeuge": self.tools.schemas()} if self._nativ else {}),
                **({"denken": denken} if denken else {}))
            provider, model = reply.provider, reply.model
            fell_back = fell_back or reply.fell_back
            text = reply.text
            _verbrauch_addieren(kosten, getattr(reply, "verbrauch", {}))

            # 1. Nativ: das Modell hat Werkzeuge aufgerufen (DESIGN, Regel „Aufrufe, nicht Text“).
            #    Ein Aufruf ohne Text ist gueltig -- hier wird nicht auf
            #    `text` geschaut, sondern auf die Liste.
            aufrufe_nativ = list(getattr(reply, "werkzeuge", ()) or [])
            if aufrufe_nativ:
                aufrufe = aufrufe_nativ[:MAX_WERKZEUGE_JE_RUNDE]
                log.info("Runde %d: %s/%s rief nativ %s", turn + 1, provider,
                         model, ", ".join(a["name"] for a in aufrufe))
                nachricht = {
                    "role": "assistant", "content": text,
                    # Ollama-Form; die Uebersetzung je Anbieter macht das
                    # Gateway (Regel „Aufrufe, nicht Text“), hier steht das neutrale Ergebnis.
                    "tool_calls": [{"function": {"name": a["name"],
                                                 "arguments": a.get("argumente", {})}}
                                   for a in aufrufe],
                }
                # Denktext anhängen (Fund am Pi, 15.11.2026): DeepSeek
                # verlangt im Denkmodus mit Werkzeugen, dass
                # `reasoning_content` früherer Runden im Kontext steht --
                # sonst HTTP 400 „must be passed back", und der Agent fällt
                # still auf einen anderen Anbieter zurück. Das Gateway
                # übersetzt `gedacht` je Anbieter (DeepSeek: reasoning_content,
                # Ollama: wird entfernt).
                if getattr(reply, "gedacht", ""):
                    nachricht["gedacht"] = reply.gedacht
                    self._gedacht = reply.gedacht
                self.history.append(nachricht)
                for a in aufrufe:
                    out = self._fuehre_aus(a["name"], a.get("argumente") or {}, steps)
                    self.history.append({"role": "tool", "content": out,
                                         "tool_name": a["name"]})
                    if self._recht_stopp(steps):
                        return Result(self._recht_ende, steps, provider, model,
                                      fell_back, self.guard.calls, dict(kosten))
                continue

            # Nativer Weg: Ein Textaufruf wird NICHT ausgefuehrt (smilez,
            # 15.11.2026). Er kostet Tokens in jeder Runde, kommt nie als
            # Werkzeugnachricht an (DeepSeek: HTTP 422 "missing field
            # tool_call_id") und tauescht eine Ausfuehrung vor, die es nicht
            # gibt. Stattdessen eine Ruege und eine neue Runde. Ein **zweiter**
            # Textaufruf wird nicht mehr als Antwort durchgereicht (er
            # behauptet eine Ausfuehrung, die es nicht gab) — der Aufruf fliegt
            # aus dem Text, und der Nutzer hoert, dass es nicht ging.
            if self._nativ:
                # Rückfall (15.11.2026, 766f381): Das Modell hat den Aufruf
                # **in den Text** geschrieben — als Codeblock, als ``TOOL: …``
                # oder (seit 05:00) als **nacktes** JSON. Am Pi stand so ein
                # Aufruf als Text in der Chatblase und wurde nie ausgeführt;
                # die Antwort behauptete eine Ausführung, die es nicht gab.
                # Native Aufrufe sind der Standard; trifft das Modell sie
                # nicht, wird der Textaufruf ausgeführt, damit aus dem Befehl
                # ein Ergebnis wird — und das Ergebnis geht als
                # Werkzeug-nachricht **an das Modell zurück**, nicht an den
                # Nutzer. Die Rüge bleibt (Protokoll + Hinweis, einmal je
                # Auftrag) und sagt jetzt, was wirklich passiert ist.
                bekannt = set(self.tools.names())
                aufrufe = textaufrufe(text, bekannt=bekannt)
                if aufrufe:
                    reste = text_bereinigen(text, bekannt=bekannt)
                    log.warning("Textaufruf statt Werkzeugschnittstelle "
                                "(ausgeführt): %s", _kurz(text))
                    if not geruegt:
                        geruegt = True
                        steps.append(Step("error",
                                          "Werkzeugaufruf im Text — als Rückfall ausgeführt"))
                        # Den Verlauf säubern: ein Textaufruf im Fenster
                        # lehrt das Modell, es wieder so zu tun.
                        self.history.append({"role": "assistant",
                                             "content": reste})
                        self.history.append({"role": "user",
                                             "content": RUEGE_AUSGEFUEHRT})
                    else:
                        self.history.append({"role": "assistant",
                                             "content": reste})
                    for aufruf in aufrufe[:MAX_WERKZEUGE_JE_RUNDE]:
                        out = self._fuehre_aus(aufruf["name"],
                                               aufruf.get("argumente") or {},
                                               steps, weg="text")
                        self.history.append({"role": "tool", "content": out,
                                             "tool_name": aufruf["name"]})
                        if self._recht_stopp(steps):
                            return Result(self._recht_ende, steps, provider,
                                          model, fell_back, self.guard.calls,
                                          dict(kosten))
                    continue
                self.history.append({"role": "assistant", "content": text})
                steps.append(Step("text", text[:80]))
                self._state("spricht")
                return Result(text, steps, provider, model, fell_back,
                              self.guard.calls, dict(kosten))

            call = CALL_RE.search(text)
            if not call:
                self.history.append({"role": "assistant", "content": text})
                steps.append(Step("text", text[:80]))
                self._state("spricht")
                return Result(text, steps, provider, model, fell_back,
                              self.guard.calls, dict(kosten))

            name, raw_args = call.group(1), call.group(2)
            before = text[: call.start()].strip()
            self.history.append({"role": "assistant", "content": text})

            # 1. Reparieren und vorprüfen
            spec = self.tools.get(name)
            if spec is None:
                out = (f"Fehler: Werkzeug {name!r} gibt es nicht. "
                       f"Verfügbar: {', '.join(self.tools.names())}.")
                verdict = self.guard.check(name, raw_args)
                if verdict.blocked:
                    out = verdict.message or out
                    steps.append(Step("blocked", out, name))
                    self.guard.record(name, raw_args, out)
                    return Result(before or out, steps, provider, model,
                                  fell_back, self.guard.calls, dict(kosten))
                self.guard.record(name, raw_args, out)
                steps.append(Step("error", out, name))
                self.history.append({"role": "user", "content": out})
                continue

            notizen: list[str] = []
            try:
                args, notizen = preflight_notiert(spec.spec, raw_args)
            except PreflightError as exc:
                out = str(exc)
                self.guard.record(name, raw_args, out)
                steps.append(Step("error", out, name))
                self.history.append({"role": "user", "content": out})
                continue

            # 2. Schleife prüfen -- vor der Ausführung
            verdict = self.guard.check(name, args)
            if verdict.level is Level.STOP:
                steps.append(Step("blocked", verdict.message or "", name))
                self._state("verwirrt")
                return Result(before or (verdict.message or ""), steps,
                              provider, model, fell_back, self.guard.calls,
                              dict(kosten))
            if verdict.level is Level.BLOCK:
                out = verdict.message or "Aufruf verhindert."
                self.guard.record(name, args, out)
                steps.append(Step("blocked", out, name))
                self._state("verwirrt")
                self.history.append({"role": "user", "content": out})
                continue
            if verdict.level is Level.WARN and verdict.message:
                self.history.append({"role": "user", "content": verdict.message})
                steps.append(Step("warn", verdict.message, name))

            # 3. Ausführen -- die Schranke sitzt in der Toolbox
            # Der Zustand haengt am WERKZEUG (smilez, 12.12.2026): Dateiarbeit
            # ist "arbeitet" (Tastatur), alles nach draussen "werkzeug"
            # (Presslufthammer). Vorher meldete jeder Aufruf "arbeitet".
            self._state(zustand_fuer(name))
            _start = _t.monotonic()
            out = self.tools.call(name, args)
            self.guard.record(name, args, out)
            steps.append(Step("tool", out[:80], name,
                              dauer_ms(_start), "text"))
            # Rechte-Schleife zaehlen (smilez, 12.12.2026)
            self._recht_buchen(name, out, steps)
            # Was preflight repariert hat, MUSS beim Modell ankommen (Befund
            # F1, 04.10.2026): sonst schickt es denselben kaputten Aufruf
            # wieder, und niemand kann sagen, warum er trotzdem lief.
            if notizen:
                for n in notizen:
                    steps.append(Step("warn", n, name))
                self.history.append({"role": "user", "content":
                                     "Hinweis zu den Argumenten: "
                                     + "; ".join(notizen)})
            self.history.append({"role": "user",
                                 "content": f"Ergebnis von {name}:\n{out}"})

        # Umläufe aufgebraucht: das ist eine Auskunft, kein Absturz — aber
        # nicht das Ende. Die Wrap-up-Runde gehört dem Ergebnis (DESIGN,
        # Muster 5): ohne sie endet der Lauf mitten in einem Werkzeugaufruf
        # und der Nutzer liest „Ich komme hier nicht weiter."
        steps.append(Step("error", f"{self.max_turns} Umläufe aufgebraucht"))
        abschluss = self._wrapup(denken, steps, kosten, anbieter, modell)
        if abschluss:
            text = abschluss
        return Result(
            text or "Ich komme hier nicht weiter.",
            steps, provider, model, fell_back, self.guard.calls,
            dict(kosten))

    def _wrapup(self, denken: str, steps: list[Step], kosten: dict,
                anbieter: str, modell: str) -> str:
        """Eine letzte Runde **ohne Werkzeuge** — das Modell schreibt zusammen.

        Sie zählt nicht als Umlauf: der Deckel ist die Grenze für Arbeit,
        nicht für das Aufschreiben. Scheitert der Aufruf, bleibt es beim
        bisherigen Text; die Runde darf den Lauf nicht schlechter machen.
        """
        self.history.append({"role": "user", "content": WRAPUP_AUFTRAG})
        wahl = f"{anbieter}/{modell}" if anbieter and modell else (anbieter or "")
        versuch = {"bevorzugt": wahl or None}
        if self._nativ:
            versuch["werkzeuge"] = []          # leer = keine Schnittstelle
        if denken:
            versuch["denken"] = denken
        try:
            system_w, verlauf_w = self.mit_woerterbuch(self._system(), self.history)
            reply = self.registry.call(self.task, "", verlauf_w,
                                       system_w, **versuch)
        except Exception as exc:                 # noqa: BLE001
            log.warning("Wrap-up-Runde fehlgeschlagen: %s", exc)
            steps.append(Step("error", f"Wrap-up fehlgeschlagen: {exc}"))
            return ""
        _verbrauch_addieren(kosten, getattr(reply, "verbrauch", {}))
        text = (reply.text or "").strip()
        if text:
            steps.append(Step("text", text[:80]))
            self._state("spricht")
        return text

    def _fuehre_aus(self, name: str, args: dict, steps: list[Step],
                    weg: str = "nativ") -> str:
        """Ein Werkzeug ausführen, das das Modell selbst benannt hat (Regel „Aufrufe, nicht Text“).

        Dieselben Schranken wie im Textweg: unbekanntes Werkzeug, Schleife,
        Sicherheit — die sitzt in der Toolbox.

        **Auch hier läuft `preflight`** (Befund F1, 04.10.2026): Die
        Argumente kommen zwar als Objekt, aber nicht geprüft — ein Modell
        schickt ohne Weiteres ein Feld, das das Werkzeug nicht kennt, oder
        lässt ein Pflichtfeld weg. Bis zum 29.11. ging beides ungeprüft
        durch, und die Notiz aus `preflight` hätte auch hier niemanden
        erreicht.
        """
        spec = self.tools.get(name)
        if spec is None:
            out = (f"Fehler: Werkzeug {name!r} gibt es nicht. "
                   f"Verfügbar: {', '.join(self.tools.names())}.")
            self.guard.record(name, args, out)
            steps.append(Step("error", out, name))
            return out
        notizen: list[str] = []
        if spec is not None:
            try:
                args, notizen = preflight_notiert(spec.spec, args)
            except PreflightError as exc:
                out = str(exc)
                self.guard.record(name, args, out)
                steps.append(Step("error", out, name))
                return out
        verdict = self.guard.check(name, args)
        if verdict.level is Level.STOP:
            out = verdict.message or "Angehalten."
            steps.append(Step("blocked", out, name))
            self._state("verwirrt")
            return out
        if verdict.level is Level.BLOCK:
            out = verdict.message or "Aufruf verhindert."
            self.guard.record(name, args, out)
            steps.append(Step("blocked", out, name))
            self._state("verwirrt")
            return out
        if verdict.level is Level.WARN and verdict.message:
            steps.append(Step("warn", verdict.message, name))

        # Der Zustand haengt am WERKZEUG (smilez, 12.12.2026) -- dieselbe
        # Regel wie in `_run`: Dateiarbeit ist "arbeitet", alles nach draussen
        # "werkzeug". Zwei Stellen, eine Wahrheit (`zustand_fuer`).
        self._state(zustand_fuer(name))
        start = _t.monotonic()
        out = self.tools.call(name, args)
        self.guard.record(name, args, out)
        steps.append(Step("tool", out[:80], name,
                          dauer_ms(start), weg))
        # Rechte-Schleife zaehlen (smilez, 12.12.2026) -- DIES ist die Stelle,
        # die im Betrieb laeuft; die zweite in `_run` ist der Text-Weg.
        self._recht_buchen(name, out, steps)
        # Protokoll (DESIGN, Regel „Aufrufe, nicht Text", Nachtrag 15.11.2026):
        # ohne diese Zeile war "es passiert nichts" nicht prüfbar.
        log.info("Werkzeug %s %s -> %d Zeichen in %.2f s: %s",
                 name, _args_kurz(args), len(out),
                 _t.monotonic() - start, _kurz(out))
        # Was `preflight` repariert hat, gehört in die Werkzeugnachricht: sie
        # ist die Stelle, die das Modell in der nächsten Runde sicher liest
        # (Befund F1). Ein eigener Schritt macht es im Verlauf sichtbar.
        if notizen:
            for n in notizen:
                steps.append(Step("warn", n, name))
            out = ("Hinweis zu den Argumenten: " + "; ".join(notizen)
                   + "\n\n" + out)
        return out

    def mit_woerterbuch(self, system: str, verlauf: list[dict]) -> tuple[str, list[dict]]:
        """Was das Modell liest: Systemtext und Verlauf mit In-Context-Wörterbuch
        (LTSC, verlustfrei — Papier 14.11.2026, Stufe 1).

        ``self.woerterbuch`` ist die Tabelle aus ``verdichten_jetzt`` (Befehl
        /compact). Ist sie leer, bleibt alles, wie es ist: ``self.history``
        und ``verlauf.jsonl`` werden nie ersetzt, nur die Kopie für den Aufruf.
        """
        if not self.woerterbuch:
            return system, verlauf
        hist = woerterbuch.verlauf_ersetzen(verlauf, self.woerterbuch)
        return (woerterbuch.ersetzen(system, self.woerterbuch) + "\n\n"
                + woerterbuch.kopf(self.woerterbuch)), hist

    def verdichten_jetzt(self) -> dict:
        """In-Context-Wörterbuch für den Verlauf bauen (Befehl /compact).

        Papier „Kontext aus Chathistorie" (14.11.2026,
        ``analyse/2026-11-14-kontext-kompression.md``), Stufe 1: wiederkehrende
        Phrasen durch Makros ``[w1]``, ``[w2]`` … ersetzen, Wörterbuch vorn im
        Prompt. Verlustfrei (``woerterbuch.aufloesen`` macht es rückgängig;
        der Originaltext bleibt in ``verlauf.jsonl``).

        Rückgabe: ``{eintraege, vorher, nachher}`` — geschätzte Tokens
        (``estimate_tokens``) vor/nach, Wörterbuch mitgezählt.
        """
        system = self._system()
        vorher = estimate_tokens(
            [{"role": "system", "content": system}] + list(self.history))
        texte = [system] + [woerterbuch.inhalt(m) for m in self.history]
        tabelle = woerterbuch.tabelle_bauen(texte)
        self.woerterbuch = tabelle
        # Auf die Platte, neben verlauf.jsonl (20.12.2026): die Tabelle lag
        # bis dahin nur im Speicher und war nach einem Dienst-Neustart weg.
        # Eine leere Tabelle wird auch geschrieben — sie sagt „kein
        # Wörterbuch", und ein altes darf dann nicht wieder auftauchen.
        abl = getattr(self.history, "ablage", None)
        if abl is not None:
            try:
                abl.woerterbuch_schreiben(tabelle, getattr(self.history, "sid", None))
            except Exception:                    # noqa: BLE001 — Kompression ist Beiwerk
                log.warning("Wörterbuch nicht gespeichert", exc_info=True)
        if not tabelle:
            return {"eintraege": 0, "vorher": vorher, "nachher": vorher}
        neu = woerterbuch.kopf(tabelle)
        system2 = woerterbuch.ersetzen(system, tabelle) + "\n\n" + neu
        hist = woerterbuch.verlauf_ersetzen(list(self.history), tabelle)
        nachher = estimate_tokens(
            [{"role": "system", "content": system2}] + hist)
        return {"eintraege": len(tabelle), "vorher": vorher, "nachher": nachher}

    def _compact(self) -> None:
        """Den Verlauf verdichten — **ohne Modell** (DESIGN, Regel 8d).

        Bis zum 14.11.2026 fasste hier ein billiges Modell fünf Sätze
        zusammen, und der Rest des Verlaufs war weg. Jetzt gilt:
        Gelöscht wird nichts, ins Fenster kommt ein Gerüst mit
        **Fundstellen** (``verlauf.jsonl``, Zeilenbereich), die offenen
        Punkte und Entscheidungen **wörtlich**, und die letzten Turns
        bleiben wörtlich stehen. Das Werkzeug ``nachlesen`` holt den
        Wortlaut zurück.

        Ohne Ablage (Tests, Türen ohne Sitzungsdatei) wird derselbe Text
        gebaut, nur ohne Zeilenbezug — nicht „irgendwie gekürzt".
        """
        if len(self.history) <= 6:
            return
        gesamt = list(self.history)
        # Die Einheit ist die **Runde**, nicht die Nachricht: Ein Schnitt
        # zwischen Werkzeugaufruf und Ergebnis wäre sinnentstellend
        # (Papier OPENMINIS-MUSTER §2.3, Punkt 7).
        schnitt = schnittindex(gesamt)

        hist = self.history
        von = bis = 0
        if isinstance(hist, Verlauf):
            try:
                # Fundstelle der Nachrichten, die verdichtet werden — der
                # wörtliche Rest am Ende bekommt keinen Verweis.
                von, bis = hist.zeilenbereich(
                    schnitt, abstand=len(gesamt) - schnitt)
            except Exception as exc:            # Ablage kaputt: kein Abbruch
                log.warning("Zeilenbereich nicht lesbar: %s", exc)

        bericht = verdichte(gesamt, von=von or 1, bis=bis or 0)
        if not bericht.vollstaendig:
            log.warning("Verdichtung unvollständig: %d Abschnitte ausgelassen",
                        bericht.ausgelassen)

        if isinstance(hist, Verlauf):
            # Auf der Platte: das Protokoll behält alles (Regel 8d).
            hist.verdichten(bericht.text, len(gesamt) - schnitt,
                                    zeilen_von=bericht.zeilen_von,
                                    zeilen_bis=bericht.zeilen_bis)
        else:
            rest = gesamt[schnitt:]
            self.history = ([{"role": "user", "content": bericht.text}]
                            if bericht.text else []) + rest

    #: Marke einer ausgelagerten Werkzeugmeldung (siehe `_offload`).
    AUSGELAGERT = "[Ausgelagert: "

    def _offload(self, grenze: int) -> int:
        """Lange Werkzeugergebnisse in Dateien auslagern (Action.OFFLOAD).

        Bis 19.12.2026 erkannte `_check_context` OFFLOAD und der Loop tat
        nichts -- COMPACT und EXHAUSTED waren behandelt, OFFLOAD fiel durch.
        Bei grossen Fenstern greift OFFLOAD VOR der Verdichtung (Rest 20 K bei
        128 K), dort lief es also immer ins Leere.

        Jetzt wandern die groessten Werkzeugmeldungen in
        ``sitzungen/<id>/ausgelagert/`` neben ``verlauf.jsonl``; im Fenster
        bleibt ein Verweis (Pfad und Laenge). Geloescht wird nichts: das
        Protokoll behaelt ohnehin alles (Regel 8d), und die Datei ist mit
        ``read_file`` lesbar (Pfad relativ zum Heimatordner).

        Ohne Ablage (Tests, Tueren ohne Sitzungsdatei) wird nichts erfunden:
        es wird GESAGT und 0 zurueckgegeben.
        Rueckgabe: Zahl der ausgelagerten Meldungen.
        """
        if not isinstance(self.history, Verlauf):
            log.info("Auslagern: Verlauf ohne Ablage -- nichts ausgelagert")
            return 0
        hist = self.history
        if estimate_tokens(hist) < grenze:
            return 0
        kandidaten = sorted(
            ((len(m.get("content") or ""), i)
             for i, m in enumerate(hist)
             if m.get("role") == "tool"
             and isinstance(m.get("content"), str)
             and not m["content"].startswith(self.AUSGELAGERT)
             and len(m["content"]) > 400),
            reverse=True)
        if not kandidaten:
            return 0
        ziel = hist.ablage.wurzel / "sitzungen" / hist.sitzung / "ausgelagert"
        ziel.mkdir(parents=True, exist_ok=True)
        basis = hist.ablage.wurzel.parent          # der Heimatordner (Toolbox.heim)
        anzahl = 0
        for laenge, i in kandidaten:
            if estimate_tokens(hist) < grenze:
                break
            m = hist[i]
            text = m["content"]
            datei = ziel / ("%04d-%d.txt" % (anzahl + 1, i))
            datei.write_text(text, encoding="utf-8")
            try:
                pfad = str(datei.relative_to(basis))
            except ValueError:
                pfad = str(datei)
            m["content"] = ("%s%d Zeichen, %s -- mit read_file lesen]"
                            % (self.AUSGELAGERT, laenge, pfad))
            anzahl += 1
        if anzahl:
            log.info("Auslagern: %d Werkzeugmeldungen nach %s", anzahl, ziel)
        return anzahl
