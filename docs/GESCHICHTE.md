# Geschichte — verworfene Entwürfe, aufbewahrt

**Warum diese Datei eigene gibt** (smilez, 12.12.2026: *„Bitte gerade ziehen!"*):
`DESIGN.md` war auf 8.500 Zeilen gewachsen, und in mehreren Abschnitten stand
der **alte Entwurf im Fließtext**, direkt neben der geltenden Fassung. Das ist
teuer (jede Sitzung liest mit) und gefährlich: ein Agent kann eine verworfene
Regel umsetzen, weil sie wie eine geltende aussieht. Hier steht, was früher
galt — **als Geschichte**, mit dem Grund, warum es verworfen wurde. Geltend ist
allein `DESIGN.md`.

---

## Regel „Ambiente" — erste Fassung (15.11.2026, überholt am 25.11.2026)

Verworfen, weil der Zufall die **Grundstimmung** stellte (Tagesfenster,
Gewichte, Gäste, `CHANCE = 0.35`) und damit den ehrlichen Zustand des Systems
überschrieb. Was die alte Fassung trotzdem richtig hatte und was weiter gilt
(Mindestabstand, Ruhe nach dem Turn, „was es nicht gibt, wird nicht gewählt"),
steht in `DESIGN.md` unter „Neu gefasst am 25.11.2026".


**Entschieden: Fenster, Abstand, Ruhe — nicht ein freier Würfel.**

| Zeit (lokal) | Ausdrücke | Charakter |
|---|---|---|
| 06–10 | `COFFEE`, `YAWN`, `STRETCH`, `NATURE`, `WEATHER`, `EXERCISE` | aufwachen |
| 10–18 | `ROCK`, `MUSIC`, `HIPHOP`, `JAZZ`, `CLASSIC`, `REGGAE`, `HOUSE`, `TV`, `POPCORN`, `DANCE` | Grundstimmung, endlos |
| 18–23 | `BONG`, `JOINT`, `CHILL`, `MEDITATE`, `TV`, `POPCORN` | Handlungen mit Ablauf |
| 23–06 | — | Ruhe |

- **Mindestabstand 10 min** zwischen zwei Aktionen, **35 min Sperre je
  Ausdruck**. Ohne beides würfelt der Dienst im 30-s-Takt und das Gerät
  raucht den ganzen Abend.

  **Beides am 15.11.2026 verkürzt, und die Fenster verbreitert.** Vorher
  standen in 10–18 nur drei Namen bei 20 min Abstand und 90 min Sperre: die
  Sperre war länger als der Umlauf, also blieb je Takt genau **ein**
  Kandidat übrig („1 möglich" in jeder Protokollzeile), und aus dem Wurf
  wurde eine feste Reihenfolge `ROCK → CHILL → MUSIC → ROCK`. Auf dem Panel
  sah das aus wie ein eingefrorenes Gesicht — smilez: *„jetzt steht da seit
  Stunden das face chill"*. Ein Fenster mit drei Namen und eine Sperre von
  90 min vertragen sich nicht; entweder mehr Namen oder kürzere Sperre.
  Beides ist geschehen.

- **Zwei Zusagen, die den Wurf offen halten.** (a) *Nie zweimal derselbe
  Ausdruck hintereinander*, solange es im Fenster eine Alternative gibt.
  (b) *Bliebe die Sperre nur einen Kandidaten übrig, stehen die beiden am
  längsten nicht gezeigten zur Wahl* — die Sperre ist eine Vorliebe, keine
  Mauer. Ohne (b) ist die Auswahl bei dünner Bibliothek wieder eine
  Reihenfolge. Beide sind mit Gegenprobe geprüft (`tests/gegenprobe_ambiente.py`,
  8/8 Mutationen rot).
- **Wahrscheinlichkeit `CHANCE = 0.35`** je fälligem Takt: lebendig, aber
  nicht im Minutentakt.
- **Nur wenn wirklich nichts läuft:** kein Auftrag (`Session.busy`), kein
  laufender endlicher Ausdruck (`Face.laeuft`) und **mindestens fünf
  Minuten** seit der letzten Frage (`RUHE_NACH_TURN_S`, `app.py`). Ohne die
  letzte Bedingung gähnt das Gerät direkt nach einer Antwort — am 15.11.2026
  gesehen: *„warum kommt yawn bei ‚Work auf Bing prüfen'?"*. Es wirkte
  unhöflich, nicht lebendig. Das ist dieselbe Bedingung
  wie beim ehrlichen Zustand — ein Gerät, das arbeitet, raucht nicht.
- **Gäste: Handlungen dürfen überall vorkommen, aber selten** (15.11.2026,
  smilez: *„warum hast du die idle Animationen wie Joint, bong und Kaffee
  ignoriert?"*). Mit zehn Musiknamen im Tagfenster kam keine Handlung mehr
  dran, obwohl sie im Fenster stand. Neu `GAST`: `BONG`, `JOINT`, `COFFEE`
  sind tagsüber **Gäste** mit kleinem Gewicht (0,2–0,25 gegenüber 1,0). Sie
  kommen vor — etwa einmal in zwei Stunden —, verdängen aber die
  Grundstimmung nicht. Abends ist `BONG` kein Gast mehr, sondern gehört zum
  Fenster.
- **Was es nicht gibt, wird nicht gewählt.** Die Bibliothek darf kleiner
  sein als die Tabelle; fehlt ein Name, wird er übergangen, statt zu
  scheitern.
- **Kein zweiter Faden.** Die Entscheidung ist eine reine Funktion
  (`agent/ambiente.py`, `tick(stunde, frei, haelt, vorhanden)`); der Dienst
  ruft sie in seiner bestehenden 30-s-Schleife, neben `melden` und
  `erinnern`. Ein eigener Thread wäre auf einem 462-MB-Gerät teurer als der
  Nutzen und würde denselben Zustand zweimal lesen.

**Ein Gähnen ist eine Handlung, kein Dauerzustand.** `mouth.style = "yawn"`
zeichnete ein **festes** großes Oval und YAWN hatte keine `dauer_s` — der
Mund stand offen, bis etwas anderes kam (*„sieht aus als wolle er mich
fressen"*, smilez 15.11.2026). Jetzt: `gaehn_mund(phase)` rechnet die
Mundgröße (zu → offen → zu), `Renderer.einmal_zyklus()` schiebt die Phase
gedeckelt wie beim Zug-Zyklus, aber **ohne Modulo** — sie endet bei 1.0 und
bleibt dort. YAWN bringt `dauer_s = 2.4` mit und ist damit ein endlicher
Ausdruck nach Regel 9: einmal ganz, dann zurück.

**Woher die Idee kommt und was nicht übernommen wurde.** Noisy wählt alle
30–300 s per `random.choice` aus einem tageszeitlich gefilterten Idle-Pool
(`noisy_orchestrator.py:712-772`, `get_time_biased_idle_pool`). Übernommen
ist der Gedanke (Tageszeit bestimmt die Auswahl); **nicht** übernommen:
keine Abklingzeit, keine Tageshöchstzahl, keine Rücksicht auf einen
laufenden Ausdruck — in Noisy ersetzt der nächste Wurf den vorigen
jederzeit, was hier die Regel „ein endlicher Ausdruck läuft ganz" brechen
würde.

