# Changelog

Alle nennenswerten Änderungen an diesem Projekt werden hier festgehalten.

Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
die Versionierung [Semantic Versioning](https://semver.org/lang/de/) — mit
bewussten Abweichungen (alle in `docs/DESIGN.md` begründet):

1. **Ein Versionssprung bricht keine laufende Installation.** Was ein Release
   an bestehenden Installationen ändert, erledigt der Installer, nicht der
   Nutzer (Abschnitt „Versionierung").
2. **Kein `[Unreleased]`-Block.** Was committet und gepusht ist, gilt als
   released und steht unter der laufenden Version; was fehlt, steht in
   `docs/ROADMAP.md` (Abschnitt „Changelog ohne Unreleased").
3. **Zwei zusätzliche Abschnitte** nach den sechs aus Keep a Changelog:
   **Bekannte Einschränkungen** (Grenzen, die bewusst so bleiben, bis sie
   jemand ändert — nicht zu verwechseln mit dem, was auf der ROADMAP offen
   ist) und **Geprüft** (womit eine Zusage belegt wurde: Messung, Testzahl,
   Gegenprobe). Beide beantworten Fragen, die der Changelog sonst offen
   ließe: „darf ich mich darauf verlassen?" und „wo steht der Beleg?".

Je Änderung steht **eine Zeile fett** — was sich für den Nutzer ändert. Was
darunter folgt, ist der Beleg: Messung, Fundstelle, Testzahl. Kein Ersatz für
den Commit, aber die Begründung an der Stelle, an der später jemand sucht.


## [0.1.0] — Pre-Alpha, nicht getaggt

**Nicht getaggt.** Pre-Alpha bleibt ungetaggt, bis eine Fassung auf echter
Hardware gelaufen ist. Die Versionsnummer markiert den Stand, nicht ein
Release.

Alles hier Genannte ist committet und geprüft. Was noch nicht fertig ist,
steht in `docs/ROADMAP.md`; was im Repo liegt, zählt als released.

### Hinzugefügt
- **`ziel.rs` — ein Urteil für alle Tore am Gateway** (30.11.2026, DESIGN-Regel
  „Die Tore am Gateway"). Die Prüfung lag in `abruf.rs`, `suche.rs` hatte ihre
  eigene (oder keine): zwei Wahrheiten über „eigene Adresse" laufen
  auseinander. Neu an **einer** Stelle: Schema, Zugangsdaten in der Adresse,
  eigene Adressen (Loopback, RFC 1918, Link-Local, ULA, CGNAT) — und die
  **aufgelöste** Adresse mit der Bindung an genau diese.
  `abruf.rs` benutzt sie jetzt, seine eigene Kopie ist weg; `EIGENE` ist ein
  Wortlaut, kein zweites Literal.
  **Die Resolver-Naht:** `ziel::aufloesen()` ist der einzige Ort, an dem Namen
  zu Adressen werden. Ob der Systemauflöser antwortet oder ein eigener
  (unbound im Gateway), ist damit eine Betriebsentscheidung und keine
  Verzweigung im Urteil.
  Für Tests gibt es einen Ersatz-Auflöser (`ersatz_setzen`), damit Stufe 4
  nicht ins Netz greifen muss.
  Belege: `cargo test chimera-gateway` 603 ok, davon 7 neue in `ziel::`
  (eigene Bereiche, öffentliche, Namensform, Name auf eigener Adresse,
  gemischte Antwort, IP wird nicht aufgelöst, Abschalten sagt es).

- **Die CI fährt nur noch die betroffenen Tests** (30.11.2026, Auftrag
  smilez: *„ein ci test system das die Tests nur einmal laufen lassen muss und
  später nur die nutzt wo sich was geändert"*). `tools/testauswahl.py` leitet
  die Zuordnung Test → Abhängigkeit aus dem Code ab: Importe (mit dem
  Importgraph der Module, damit eine Änderung an `tools.py` den Test mitzieht,
  der `loop` importiert), Pfadangaben als Zeichenkette **und** als Kette
  (`HIER / "js" / "x.mjs"`, auch an einer Variablen), Shell-Ziele
  (`$HERE/lib/…`) und Nachbarimporte (`import test_x`). Eine Ebene tiefer:
  ein JS-Rahmen nennt die echte `.mjs`, eine Gegenprobe ihre Testdatei.
  Was sich nicht zuordnen lässt, läuft immer — 4 von 195.
  Beleg: `tests/test_testauswahl.py` 10 ok; `gegenprobe_testauswahl.py`
  **4/4 rot** (Importgraph weg, Unzuordenbare laufen nicht mehr immer,
  Präfix-Vergleich aus, Shell-Ziele aus).
- **Die Python-Gegenproben laufen endlich in der CI.** Sie waren nie
  verdrahtet — deshalb blieben neun von 56 veraltet, ohne dass es auffiel
  (sie meldeten „Stelle nicht gefunden" statt rot zu werden).
  `tests/gegenproben-quarantaene.txt` nennt jede Ausnahme mit Art
  (`geraet`/`veraltet`) und Grund; `tests/test_gegenproben_quarantaene.py`
  wacht darüber (Datei existiert, Grund vorhanden, Art bekannt, Deckel 12,
  und die Zahl wird bei jedem Lauf ausgegeben).
- **Die Auswahl gilt auch für den Installer-Job** — dieselbe Liste, dieselbe
  Regel: ohne Vergleichsstand laufen alle Tests.

- **Der Neustart-Knopf redet mit den Sockets, die es schon gibt** (smilez,
  29.11.2026: *„Die Dienste haben doch jeweils selbst eigene Sockets, reicht
  der nicht für einen Neustart? Bitte schau erst was schon da ist, bevor du
  neu baust"* — berechtigt, ich hatte es nicht getan). Gemessen: alle vier
  Sockets sind `0660` und gehören Dienstnutzer + Gruppe; **alle vier Dienste
  haben `Restart=on-failure` mit `RestartPreventExitStatus=2`**. Damit
  braucht der Knopf **kein neues Recht**: der Dienst nimmt
  `{"op":"neustart"}` auf **seinem eigenen** Socket an, antwortet und beendet
  sich mit **Code 3** — systemd zieht ihn wieder hoch. Das ist die
  schwächste Operation, die es dort gibt: wer am Ausführer-Socket sitzt,
  durfte schon Befehle ausführen.
  Betroffen: `chimera-sohelper` **und** `chimera-runner` (dasselbe Binary mit
  `--rolle run`), der Python-Dienst über `sitzung.sock`; das Gateway startet
  sich selbst wie bisher (Code 3, seit 25.11.). Die Web-Route
  `/api/status/neustart` schickt den Auftrag an den passenden Socket, der
  Knopf steht im Reiter „Status" an jeder Dienstzeile mit Rückfrage.
  Beleg: `cargo test chimera-sohelper` **23 ok** (drei neue: `neustart` in
  beiden Rollen, Marker in der Antwort, Code ≠ 0 und ≠ 2), `cargo test
  chimera-gateway` 595 ok.
- **Der Neustart-Knopf redet mit den Sockets, die es schon gibt** (smilez,
  29.11.2026: *„Die Dienste haben doch jeweils selbst eigene Sockets, reicht
  der nicht für einen Neustart? Bitte schau erst was schon da ist, bevor du
  neu baust"* — berechtigt, ich hatte es nicht getan). Gemessen: alle vier
  Sockets sind `0660` und gehören Dienstnutzer + Gruppe; **alle vier Dienste
  haben `Restart=on-failure` mit `RestartPreventExitStatus=2`**. Damit
  braucht der Knopf **kein neues Recht**: der Dienst nimmt
  `{"op":"neustart"}` auf **seinem eigenen** Socket an, antwortet und beendet
  sich mit **Code 3** — systemd zieht ihn wieder hoch. Das ist die
  schwächste Operation, die es dort gibt: wer am Ausführer-Socket sitzt,
  durfte schon Befehle ausführen.
  Betroffen: `chimera-sohelper` **und** `chimera-runner` (dasselbe Binary mit
  `--rolle run`), der Python-Dienst über `sitzung.sock`; das Gateway startet
  sich selbst wie bisher (Code 3, seit 25.11.). Die Web-Route
  `/api/status/neustart` schickt den Auftrag an den passenden Socket, der
  Knopf steht im Reiter „Status" an jeder Dienstzeile mit Rückfrage.
  Beleg: `cargo test chimera-sohelper` **23 ok** (drei neue: `neustart` in
  beiden Rollen, Marker in der Antwort, Code ≠ 0 und ≠ 2), `cargo test
  chimera-gateway` 595 ok.
### Geändert
- **Der Status-Reiter zeigt nur noch, was man auch bedienen kann** (smilez,
  30.11.2026, am Gerät gesehen). Vier Punkte:
  1. **Die Socket-Zeilen sind weg.** `chimera-gateway.socket` und
     `chimera-sitzung.socket` standen in der Liste, obwohl man sie nicht neu
     starten kann — was man nicht bedienen kann, gehört nicht unter einen
     Knopf. Stattdessen stehen dort die vier **Dienste**.
  2. **`chimera-sohelper` und `chimera-runner` sind sichtbar.** Sie werden
     über Sockets gestartet und laufen nur während eines Auftrags; „inaktiv"
     wäre dort der Normalfall, kein Befund. Die Sonde fragt deshalb den Socket
     und zeigt **„bereit (Socket)"** statt „inaktiv".
  3. **Der Zustand steht überall an derselben Stelle** (feste Breite,
     rechtsbündig), der Knopf **direkt links daneben** — vorher rutschte der
     Knopf an den Rand und „aktiv" in die Mitte.
  4. **Der Hinweissatz unter der Liste ist weg** — er erklärte eine
     Beschriftung, die es nach Punkt 1 und 2 nicht mehr braucht.
  Beleg: `tests/test_status_knopf_js.py` **8 ok** (lädt die echte `status.js`:
  Knopf bei den drei Diensten, keiner bei Laufzeit/Tailnet, Reihenfolge
  Titel→Knopf→Zustand, Klick schickt genau den Dienstnamen); Gegenprobe
  `tests/gegenprobe_status_knopf.py` **4/4 rot** — darunter genau der Fehler
  von gestern (`"DIENSTE"` statt `"Dienste"`).
- **Tailnet sagt jetzt, was gemeint ist.** „Stopped · chimera-pi" las sich,
  als sei das *Gerät* gestoppt; gemeint ist das Tailnet, der Name ist nur der
  Knoten. Jetzt „Tailnet aus (Knoten chimera-pi)" bzw. „Tailnet an — Knoten
  …". Die Peer-Zahl erscheint **nur, solange das Tailnet läuft** (im
  ausgeschalteten Zustand meldet tailscaled die zuletzt gesehenen Peers), und
  nach dem Schalten wird bis zu 3 s gewartet, bis tailscaled den neuen
  Zustand meldet — statt eine halbe Sekunde den alten zu zeigen.
- **Die RAM-Angabe nennt beide Zahlen** (smilez, 29.11.2026: *„da muss RAM
  verwendet gesamt (mit ramdisk) und RAM verwendet raw (ohne ramdisk)
  getrennt gezeigt werden"*). `MemTotal − MemAvailable` enthält die tmpfs —
  Seiten, die keinem Prozess gehören und nicht freigegeben werden. Neu:
  `Lage::belegt_kb()` (mit RAM-Disk) und `Lage::belegt_raw_kb()` (ohne,
  `Shmem` abgezogen); die Speicherlage-Meldung nennt beide
  („verwendet 512 MiB mit RAM-Disk, 412 MiB ohne (100 MiB davon RAM-Disk)"),
  die Statuszeile hängt „· mit RAM-Disk 512 MB" an — **nur wenn es eine
  gibt**, sonst wäre der Zusatz Rauschen. Die **Stufe** hängt weiter am
  Prozentwert mit RAM-Disk: eine tmpfs ist echter Speicher und darf die
  Warnung nicht entschärfen (DESIGN, Regel Speicherwacht).
  Beleg: `cargo test chimera-gateway` **590 ok**, zwei neue Fälle
  (`belegt_mit_und_ohne_ramdisk`: 1024/512/100 → 512 mit, 412 ohne;
  `ohne_shmem_sind_beide_zahlen_gleich`) und ein erweiterter
  (`ram_disk_ist_eine_eigene_zeile` prüft beide Zahlen im Text).
  Gegenprobe gemessen: ohne den `Shmem`-Abzug wird
  `belegt_mit_und_ohne_ramdisk` rot.
- **`tools/abgleich.sh` fragt den Stand dort, wo er jetzt steht — und prüft,
  ob das Binary zum Inhalt gehört** (29.11.2026). Nach dem Rust-Umbau schreibt
  Schritt 55 `state/rust-stand` (`<commit> <hash des rust/-Baums> <version>`);
  `state/quelle-commit` gibt es nicht mehr. Das Werkzeug las weiter die alte
  Datei, bekam `""` und meldete „Commit im Zustand: ?" — ein stiller Erfolg
  genau an der Stelle, an der es um „welcher Stand läuft hier?" geht. Jetzt:
  `rust-stand` hat Vorrang, `quelle-commit` bleibt als Rückfall für alte
  Installationen, und der Hash des `rust/`-Baums im Quellbaum wird gegen den
  im Zustand gehalten (gleiche Rechnung wie `rust_baum_hash`). Fehlt der
  Stand, obwohl ein `rust/`-Baum da ist, ist das ein **Befund**, kein
  Hinweis. Der Vergleich selbst läuft über Prüfsummenlisten statt `diff -r
  -x`: BusyBox-diff kennt `-x` nicht („unrecognized option") und das
  Ausgabeformat hängt vom Werkzeug ab.
  Beleg: am Pi `80f000b` / `rust/-Baum 224a522b…` wie im Zustand, 476
  Dateien gleich, rc 0; `installer/tests/test-abgleich-tool.sh` 26 ok unter
  `sh`, `dash` und `busybox sh`; `counter-check-abgleich-tool.sh` 5/5 rot.
- **Der Zufall stellt nicht mehr das Gesicht — Systemzustände haben Vorrang**
  (smilez 25.11.2026: *„heute überschreibt der random Wechsel die system
  stati … system überschreibt filler"*). Am Gerät gemessen: ein endloser
  Zufallsausdruck (`ROCK`) wurde zum **Idle-Gesicht** (`wartet` → `ROCK`
  statt `IDLE`), ein endlicher (`JOINT`, 13 s) **schluckte** sogar einen
  hereinkommenden Zustand (`denkt` blieb `JOINT`). Neu: `Face.set_filler()`
  setzt kein Agentengesicht und sperrt nichts, `show_state()` bricht einen
  laufenden Filler ab, nach Ablauf steht wieder `IDLE`.
- **Filler sind Handlungen statt Grundstimmung** (smilez 25.11.2026: *„bei
  idle muss idle mood sein, bis auf nach einer random Ruhezeit … Kaffee,
  Joint oder Bong … alles andere seltener, nie morgens oder abends"*).
  Kandidaten nur noch `COFFEE`, `JOINT`, `BONG`; Fenster 05–11 / 11–18 /
  18–24 / 00–05, tagsüber Musik mit kleinem Gewicht, die drei als Gast.
  `CHANCE` entfällt: nach der Ruhezeit läuft **genau ein** Filler, einmal
  ganz (feste Länge, sonst `FILLER_SEKUNDEN = 20 s`), nie zweimal derselbe.
- **Die Ruhezeit vor einem Filler ist einstellbar** — Vorgabe **5 bis 15
  Minuten**, zufällig gezogen (`agent/ambiente.py`), in der Ablage als
  `filler_ruhe_min_minuten` / `filler_ruhe_max_minuten` (1–120, geordnet),
  gelesen bei jedem Takt (`app.ambient_takt`). Beleg: `tests/test_ambiente.py`
  30 ok, `tests/gegenprobe_ambiente.py` 4/4 rot.
- **Der Kanalhinweis steht nicht mehr im Prompt** — `session.ask` gibt ihn
  getrennt mit (`kanal=`), `Channel.hint()` bleibt unverändert. Alte Verläufe
  mit `[Kanal: …]` im Text bleiben lesbar: `zerlegen()` blendet sie weiterhin
  aus, umgebaut wird nichts (Regel 8d).
- **Reiter Einstellungen nutzt die volle Breite** (smilez: warum nutzen
  die Einstellungen nur eine Seite?): `max-width:44rem` war eine
  Eigenmächtigkeit dieses Moduls — alle anderen Reiter nutzen die Breite.
- **Bong, Joint und Kaffee sind zu Gast** (15.11.2026, smilez: *„warum hast
  du die idle Animationen wie Joint, bong und Kaffee ignoriert?"*): Mit zehn
  Musiknamen im Tagfenster kam keine Handlung mehr an die Reihe, obwohl sie
  im Fenster stand. Neu `GAST` mit eigenem Gewicht — `BONG`, `JOINT`,
  `COFFEE` erscheinen tagsüber mit 0,2–0,25 statt 1,0, also etwa einmal in
  zwei Stunden statt nie. Die Wahl würfelt gewichtet (`gewicht(name, stunde)`),
  nicht mehr gleichverteilt.
- **Ambiente würfelt wieder, statt abzuspulen** (15.11.2026, smilez: *„jetzt
  steht da seit Stunden das face chill und die Wechsellogik scheint nicht zu
  greifen"*): Bei drei Namen im Fenster, 20 min Abstand und 90 min Sperre
  blieb je Takt genau **ein** Kandidat übrig — das Protokoll am Pi sagte in
  jeder Zeile „1 möglich", und die Folge war fest: `ROCK → CHILL → MUSIC →
  ROCK`. Die Sperre war länger als der Umlauf. Neu: Fenster verbreitert
  (10–18 zehn statt drei Namen), `MIN_ABSTAND_S` 20 → **10 min**,
  `SPERRE_JE_AUSDRUCK_S` 90 → **35 min**. Zwei Zusagen halten den Wurf
  offen: nie zweimal derselbe Ausdruck hintereinander (solange es eine
  Alternative gibt) und — bei dünner Bibliothek — die beiden am längsten
  nicht gezeigten zur Wahl, statt eines erzwungenen. Protokollzeile nennt
  jetzt „X von Y möglich". Tests 30, Gegenprobe 8/8 rot.
- **Ein Gähnen öffnet und schließt den Mund** (15.11.2026, smilez: *„die
  Animation yawn dauert zu lange, sieht aus als wolle er mich fressen"*):
  `mouth.style == "yawn"` war ein festes Oval ohne Bewegung. Neu
  `gaehn_mund(phase)` (zu → offen → zu, reine Rechnung) und
  `Renderer.einmal_zyklus()` — gedeckelte Phase wie beim Zug-Zyklus, aber
  **ohne Modulo**: sie läuft einmal und bleibt am Ende. `YAWN` bekommt
  `dauer_s = 2.4`.
- **Die Umgebung handelt erst nach echter Ruhe** (15.11.2026, smilez: *„warum
  kommt yawn bei ‚Work auf Bing prüfen'?"*): `RUHE_NACH_TURN_S` = 5 min seit
  der letzten Frage, sonst kein selbsttätiger Ausdruck. Direkt nach einer
  Antwort zu gähnen wirkt unhöflich, nicht lebendig.
- **Ein endlicher Ausdruck läuft ganz und sperrt, ein endloser sperrt nicht**
  (15.11.2026, smilez: *„bong friert mitten in der mood Animation ein"*):
  `Face._dauer_von` hebt die Modellangabe auf die eigene Länge des Ausdrucks
  (`max(dauer, dauer_s)`) — vorher nahm `set_face BONG dauer=4` einen
  13-Sekunden-Zug nach 4 s zurück. `dauer` 0 heißt bei endlichem Ausdruck
  „einmal ganz". `Face._haelt` sperrt jetzt **nur** einen laufenden endlichen
  Ausdruck; ein endloser (ROCK) ist das stehende Gesicht und wird von
  Zuständen abgelöst, statt sie für immer zu blockieren.
- **Das Gesicht behauptet keine Tätigkeit mehr, die nicht läuft**
  (15.11.2026, smilez: *„zeigt er Work … aber da das llm nicht arbeitet ist
  der Zustand gelogen"*): `STATE_ANSPRUCH` sammelt die Ausdrücke, die einem
  Zustand gehören (WORK, CURIOUS, SPEAK, LISTEN, CHAOS, SAD); `_ruhegesicht`
  nimmt sie in der Ruhe zurück. Stimmungen ohne Tätigkeitsanspruch (BONG,
  ROCK, COFFEE, eigene Moods) bleiben stehen.
- **Vier Regeln nachgezogen, bevor gebaut wird** (15.11.2026, nach dem
  Deploy am Pi): (1) „Aufrufe, nicht Text" — ein **nacktes** JSON-Objekt
  zählt als Werkzeugaufruf, wenn der Name ein bekanntes Werkzeug ist
  (gesehen am Pi: das Modell schrieb den Aufruf ohne Codezaun, er landete als
  Antwort beim Nutzer, nichts wurde ausgeführt); (2) dieselbe Regel — zwei
  Rüge-Texte statt einem, weil `RUEGE_TEXT_AUFTRAG` „nicht ausgeführt" sagte,
  während der Rückfall genau das tut; (3) „Sprechgesicht" Punkt 8 — der
  Ablauf einer Frist setzt `_agent_mood` auf den **vorherigen** Ausdruck,
  nicht auf leer (am Pi: `IDLE` statt WORK); (4) Muster 5 in „Übernommene
  Muster aus OpenMinis" — `max_turns` von 8 auf 30 und eine **Wrap-up-Runde**
  ohne Werkzeuge am Deckel, weil 8 Umläufe × 3 Werkzeuge die Schleifenbremse
  (Warnung ab 10 gleichen Aufrufen) nie erreichen konnten. Der Bau steht in
  `docs/ROADMAP.md`, „Aus dem Deploy vom 15.11.2026".
- **Zwei Funktionen heißen jetzt verschieden** (15.11.2026): `ablage.ohne_textaufrufe`
  und `loop.ohne_textaufrufe` taten Verschiedenes (Nachrichtenliste beim
  Laden gegen Zeichenkette je Runde) — ein Name mit zwei Bedeutungen, beim
  Verwechseln kein Fehler, sondern ein falsches Ergebnis. Jetzt
  `ablage.fenster_bereinigen` und `loop.text_bereinigen`; Tests, Gegenprobe
  und DESIGN-Verweise mit umbenannt.
- **Die zwei offenen Aufträge vom 15.11. stehen jetzt im Design** (15.11.2026):
  Design-Erst-Regel nachgezogen, bevor gebaut wird. `docs/DESIGN.md` 3.3b
  „Nachtrag" hält „der Agent baut sein Gesicht selbst" fest (Werkzeug
  `mood_anlegen` existiert, **niemand ruft es auf**; Kern ist `STATE_MOODS` in
  `agent/face.py`, sonst zeigt niemand die gebauten Ausdrücke), die Regel
  „Anzeigefelder" den Auftrag „zwei Infoleisten à 13 px" (bisher nur eine
  Leiste unten, `FACE_CY` rechnet gegen die volle Höhe). Beide samt offenen
  Entscheidungen auch in `docs/ROADMAP.md` (Betrieb), dazu der flaky
  Socket-Test `dienst::tests::verwaister_socket_wird_ersetzt`.
- **`wartet` führt auf das Agentengesicht zurück, nicht auf IDLE** (15.11.2026,
  Fund am Pi): `set_face CHAOS` meldete „Ausdruck gesetzt", die nächste
  Nachricht trug trotzdem `[Gesicht: active=mood_idle]` — `run()` meldet am
  Turn-Ende `wartet`, und `wartet` setzte hart `IDLE`. Jedes vom Agenten
  gesetzte Gesicht war damit nach Sekunden weg; auf dem Display war nichts zu
  sehen, egal was der Agent setzte. `Face` merkt sich jetzt den zuletzt vom
  Agenten gesetzten Ausdruck und `wartet` zeigt diesen, solange er noch in der
  Bibliothek steht (sonst `IDLE`). Neu `tests/test_ruhegesicht.py` (10 ok) und
  `tests/gegenprobe_gesicht_und_verlauf.py` (6/6 rot).
- **Werkzeuge laufen über die Schnittstelle, nicht über Text** (15.11.2026,
  Auftrag smilez): Der Systemprompt lehrte weiter `TOOL: name {…}` und
  schickte zusätzlich die Werkzeugschemas mit — zwei Wege gleichzeitig, und
  der Textweg war die Fehlerquelle (ein `TOOL:` im Text ist keine
  Werkzeugnachricht; DeepSeek antwortete mit HTTP 422). Jetzt:
  `SYSTEM_TEMPLATE_NATIV` **ohne** Aufrufsyntax und **ohne** die
  Werkzeugliste (die Schemas gehen ohnehin mit — das spart Tokens in jeder
  Runde), und ein Textaufruf wird **nicht** mehr ausgeführt, sondern einmal
  gerügt und die Runde wiederholt. Der Textweg bleibt nur für Anbieter ohne
  Werkzeug-Schnittstelle (`_nativ = False`). Tests: 10 neue in
  `tests/test_agent.py` (174 ok), `tests/gegenprobe_werkzeug_weg.py` 4/4 rot.
- **Der Systemprompt führt das Gesicht** (14.11.2026, Auftrag smilez): neuer
  fester Abschnitt `GESICHT_TEMPLATE` in `agent/loop.py` — kürzester Weg
  (`set_face <NAME>`), neue Ausdrücke nur **bei einer Änderung**, die vier
  Werkzeuge in einer Zeile (`set_face`, `moods`, `mood_anlegen`,
  `mood_entfernen`, dazu `read_skill`-freier Hinweis). Der **aktive**
  Ausdruck steht nicht dort, sondern als letzte Zeile der neuen Nachricht
  (`[Gesicht: active=mood_idle]`, `Agent._mit_laufzeit`), weil ein
  wechselnder Wert im Systemprompt jeden Cache ungültig macht (DESIGN 5q).
  Ohne Gesicht entfällt beides. Tests: 14 neue in `tests/test_agent.py`
  (164 ok), `tests/gegenprobe_gesicht_prompt.py` **5/5 rot**.

- **Ein Verlaufsabruf liest nur noch die Seite, nicht den ganzen Verlauf**
  (8d): `Ablage.lesen_seite(sid, max, vor)` liest rückwärts in 64-KiB-Blöcken,
  `anzahl(sid)` zählt Zeilen ohne Dicts. Die Op `lesen` im Sitzungs-Socket
  nutzt beides; `lesen()` bleibt für Export, Übergabe und das Abspielen des
  Fensters. Gemessen mit 20 000 Einträgen: Speicherspitze 24 KiB gegen 13 MiB,
  Seite gleich wie `sitzung_socket.seite()` (9 Wertepaare, Blockgrenzen
  absichtlich mitten in Zeilen). Eine halb geschriebene letzte Zeile
  verschiebt die Seite nicht; `anzahl` zählt die Zeilen der Datei. Der Test
  ist zugleich das Abnahmekriterium für `chimera-sitzung` in Rust.
  Gegenproben: vier Mutationen (Grenzverlust, `vor` ignoriert, leere Zeilen
  mitgezählt, alles-lesen) — jede wird rot.
- **Vier Entscheidungen vom 14.11. ins Design eingetragen** (noch kein Code;
  die Reihenfolge steht in `docs/ROADMAP.md`, Phase „Echte Lücken"):
  (a) **Freigabe bekommt einen dritten Modus** `offen_nach_vorschlag` —
  `positivliste` und `offen` bleiben beide bestehen; im dritten Modus gilt
  offen nur für Ziele, die der Nutzer **angenommen** hat, ein Vorschlag des
  Agenten wirkt nie von selbst (DESIGN, Regel „Freigabe je Werkzeug auf Zeit").
  (b) **Übergabe in drei Modi** `zustand` (Vorgabe, 0 Tokens), `modell`,
  `hybrid` (Entwurf vorlegen, Modell ergänzt) — die Zuteilungstabelle trennt
  dafür Entwurf (Rust) und Modellergänzung (Python). (c) **Regel
  „Lebenszeichen"**: eigener Faden schreibt `WATCHDOG=1`, der Hauptfaden darf
  `busy` mit Frist setzen, Unit `Type=notify`; Mojo bleibt die zweite Ebene.
  (d) **Netzblick** als Entwurf: passiv als Vorgabe (sendet nichts), aktiv
  nur gegen eingetragene `host:port`, kein Portscan; Name noch offen.
  Dazu zwei Lücken benannt statt gebaut: der Agent liest Protokolle nur über
  eine Gateway-Tür mit Quellenliste und Schwärzung (10e), und die Status-Op
  `status_lesen` bedient Route und Werkzeug aus **derselben** `sonden()`-Liste
  (5m). Festgehalten ist außerdem, dass **kein zweites Modell** als Prüfer
  kommt (Regel „Wer prüft, führt aus").

- **Statusbereich ist jetzt eine Liste von Feldern** (Regel „Anzeigefelder",
  14.11.): Statt einer Zeile zeichnet `display/statusline.py` Felder aus
  `display/felder/<name>.py` — ein neues Feld ist eine neue Datei, kein
  Katalog (`importlib`-Auffindung wie bei den Skills, mit gemeldeten
  Ladeproblemen). `display/layout.py` verteilt die Höhe als reine Funktion:
  Bänder ohne Lücke und ohne Überschneidung, bei Platzmangel fällt das
  unwichtigste Feld **ganz** weg statt auf unlesbare Höhe zu schrumpfen, der
  freie Platz geht an das wichtigste; passen nicht einmal die Mindesthöhen,
  ist das ein `Platzfehler` statt eines halben Bildes. `display/feld.py`
  kürzt Text mit „…" und bricht auf zwei Zeilen um — abgeschnitten wird
  nichts mehr, und Glyphen werden an der Bandkante geklemmt (vorher stand
  die letzte Zeile am Gerät über dem Bildrand). Felder: `meldung` (Gewinner
  des Verwalters bzw. Ausdrucksname, groß) und `kennwerte` (Modell ·
  Anbieter · Akku, klein, links). Der Dienst füllt die Kennwerte aus dem
  letzten Umlauf (`app._status_kontext`), nicht aus einer zweiten Quelle.
  Tests: `tests/test_anzeigefelder.py` 28 ok, Gegenprobe 4/4 rot,
  `test_statusline.py` 25 und `test_statuszeile_inhalt.py` 33 unverändert
  grün.
- **`access`/`cost` je Anbieter** (ROADMAP-Punkt, 14.11.): Zugang und
  Kostenklasse gehören jetzt zum Anbieter-**Typ**, nicht zur Connector-Zeile
  (`provider/gateway.py`, `TYP_KLASSEN`): Ollama `lokal`/`free`, DeepSeek
  `API`/`metered`, ein unbekannter Typ `metered` — die vorsichtige Seite,
  damit er nicht stillschweigend in die billige Kette rutscht.
  `GatewayAnbieter` nimmt den Typ im Konstruktor; `provider/setup.py` reicht
  ihn durch und prüft die erlaubten Typen gegen **eine** Liste
  (`gateway.CHAT_TYPEN`) statt gegen eine zweite im Aufrufer. Folge am Gerät:
  `mood_erfindung` und die übrigen billigen Aufgaben beginnen wieder lokal,
  der bezahlte Schlüssel bleibt Rückfall; das Gespräch nimmt weiter den
  stärksten Anbieter zuerst. Tests: `tests/test_gateway_provider.py` 60 ok
  (11 neu), Gegenprobe `tests/gegenprobe_anbieter_klassen.py` 5/5 rot.
- **Dokumente auf den gebauten Stand gezogen** (14.11., nach einem
  Abgleich von README, DESIGN, INSTALLER, PROVIDER, HYBRID-PLAN und
  DISPLAYS gegen Code und Gerät): Entfernt wurde nichts — was noch nicht
  gebaut ist, steht jetzt ausdrücklich als „Nicht gebaut" daneben.
  README: Sprachschicht (sherpa-onnx, TTS, VAD, Wake-Word) als ungebaut
  gekennzeichnet, Anbieterliste um DeepSeek ergänzt, Anthropic als
  „Connector da, im Betrieb nicht erreichbar" ehrlich benannt, LiteLLM und
  MCP als geplant, „mehrere Anzeigen" auf „eine gebaut" korrigiert, Web-UI
  als vorhanden statt „vielleicht später", Gateway-Abschnitt ergänzt,
  Statuszeile mit CI-Vorabmarken statt „nothing is tagged", Zustandstabelle
  mit Spalte „Built?". DESIGN: Kopf auf 14.11. datiert, „eingebaut sind
  chat und status" auf neun Module, „fünf Ablagen" auf sechs (Hosts),
  `ReadWritePaths` vollständig (neun Pfade), Rechteliste am Code,
  `op: wahl_feld_setzen` statt `wahl_setzen`, `backup_file`-Beispiel als
  geschlossen markiert; Marken „Nicht gebaut" bei 5o (Briefkasten),
  5q (Cache), 5u (Werksreset) und 8c/8d (`erinnern`, `nachlesen`) sowie im
  Regelverzeichnis. INSTALLER: „Entwurf, noch nicht implementiert" ersetzt
  (13 Module, 17 lib, 49 Tests, im Betrieb), Modultabelle um 27/46/55
  ergänzt, 99-gateway/99-sohelper statt „99 migrate (geplant)".
  HYBRID-PLAN: „der Agent fehlt" auf „beide Hälften stehen", Testzahl
  berichtigt. DISPLAYS: Whisplay 15 statt 30 Bilder/s, Stand präzisiert.
  PROVIDER: MCP und Audio-Prozess als Entwurf markiert, „Werkzeuge
  unverändert" berichtigt, Hinweis auf `cost = FREE` bei DeepSeek.
- **Die Chat-Wahl liegt jetzt bei der Sitzung** (`wahl.json`, Felder
  `anbieter`/`modell`/`denken`) statt nur im Fenster: `/api/chat/auswahl`
  liefert sie mit, die Oberfläche zeigt sie beim Öffnen und schreibt jede
  Änderung über `POST /api/chat/wahl`; `/api/chat/senden` nimmt die
  Fensterwahl, sonst die gespeicherte. Ein leerer Wert **löscht** ein Feld
  (dann gilt wieder die Reihenfolge), ungültige Kennungen, zu lange
  Modellnamen und unbekannte Denkstufen werden mit Grund abgelehnt.
- **Telegram `/modell` wählt Anbieter und Modell** (auch `/model`,
  `/modelle`): `/modell` zeigt alle Chat-Modelle mit Markierung und die
  Denkstufen des gewählten Modells, `/modell <anbieter>/<modell> [stufe]`
  (auch Nummer oder eindeutiger Name) setzt sie, `/modell aus` löscht sie.
  Jede Antwort nennt die geltende Wahl; Spezialmodelle und ungemessene sind
  nicht wählbar und werden mit Grund abgelehnt. Die Tür schickt die Wahl bei
  jeder Frage mit.

- **Anbieter, Modell und Denkstufe sind im Chat wählbar** (Auftrag smilez
  14.11.: „DeepSeek soll überall wählbar sein"): Op `modelle_auswahl` /
  `/api/chat/auswahl` liefert je Anbieter `chat` (nur **gemessene**
  `tools: true`), `spezial` (mit Art: vision/bild/audio/embedding) und
  `unbekannt` — die beiden letzten zeigt das Chat-Modul als Rubrik an, aber
  nicht wählbar. Je Modell stehen die **belegten Denkstufen** dabei (Ollama:
  `thinking` in den Fähigkeiten ⇒ aus/an; DeepSeek: aus/niedrig/hoch/max laut
  Doku). Der Chat schickt `anbieter`/`modell`/`denken` mit jeder Frage; die
  Sitzung reicht sie über `Agent.run` bis in die Registry, die damit **nur
  das gewählte Ziel** nimmt — kein stiller Rückfall auf einen anderen
  Anbieter (das war die Lücke aus `provider/gateway.py`, wo fest
  `"anbieter": "ollama"` stand). `GatewayOllama` heißt jetzt
  `GatewayAnbieter` (alter Name bleibt als Alias) und bekommt seine Kennung
  im Konstruktor; der Dienst registriert alle Anbieter aus
  `op: anbieter_liste`, deren Typ ein Chat-Modul hat. Tests: 5 in `dienst`
  (Rubriken, Denkstufen), 6 in `tests/test_gateway_provider.py` (Wahl ohne
  Rückfall, gewählte Kennung im Auftrag).
- **Die Kennung eines Anbieters wird gebildet, nicht abgefragt** (14.11.,
  Nutzerbefund: „ich weiß nicht was er in dem Feld Kennung will"): `<id>` ist
  der Dateiname von `config/anbieter/<id>.json` und `config/geheim/<id>`,
  also ein interner Name. Das Modul „Anbieter" bildet sie jetzt aus der
  Bezeichnung (`kennungAus`, Umlaute ausgeschrieben, höchstens 32 Zeichen,
  kein Trenner vorn/hinten), zeigt sie gedämpft und lässt sie nur dann
  gelten, wenn der Nutzer sie selbst anfasst; im Bereich „Schlüssel
  hinterlegen" ist sie eine **Auswahl** der vorhandenen Anbieter. Der Server
  antwortet bei einer ungültigen Kennung mit Regel **und** Vorschlag
  (`daten::id_fehlertext` / `id_vorschlag`) statt nur „ist ungueltig".
  Tests: 2 neue in `daten`, `tests/js/anbieter_kennung.mjs` (17 Fälle gegen
  dieselbe Regel wie `id_gueltig`), Gegenprobe mit 5 Mutationen.
- **Der Erinnerungston ist opt-in** (smilez, 13.11.): Er war für **offene
  Rückfragen** gedacht, nicht für jede Freigabe. `erinnern_alle` ist jetzt
  **Vorgabe 0 = aus**; wer ihn will, wählt im Modul „alle 5/10/30 Minuten".
  Eine Freigabe bleibt auch ohne Ton offen (Zaun und Negativliste gelten
  weiter) — ein Dauerpiepen bei jeder Freigabe wäre nur Lärm. Karte, `/frei`
  und der Protokolltext sagen „ohne Ton", solange keiner bestellt ist; der
  Dienst plant für einen Eintrag mit 0 gar nichts. Tests: cargo
  (`erinnern_alle` 0 erlaubt, Vorgabe aus), JS 24 Punkte („Vorgabe ist ohne
  Ton"), Python 48 („0 heisst aus"); Gegenproben um je eine Mutation
  erweitert (`ton-wird-aufgedraengt`, `aus-wird-trotzdem-gespielt`).
  Der Ton bei **offenen Rückfragen** ist damit noch nicht gebaut — er steht
  als eigener Punkt in der ROADMAP. **Am Gerät belegt** (Stand `da78746`):
  eine Freigabe ohne `erinnern_alle` bekommt `0`, und in 2 Minuten Journal
  steht keine einzige Erinnerung; mit `erinnern_alle: 60` klingelte es
  (Messtext im Eintrag „Die Erinnerung klingelt am Gerät“).
- **Freigaben laufen nicht mehr ab** (13.11., Entscheidung smilez; Stufen 1
  und 2): `freigaben::Eintrag` führt `seit` und `erinnern_alle` statt `bis`;
  `setzen` schreibt keine Frist mehr (ein mitgeschicktes `bis` wird **nicht**
  gespeichert — eine Frist in der Datei wäre eine Lüge), öffnet beim ersten
  Öffnen `seit` und lässt es beim Speichern der Listen stehen. `offen_bis`
  heißt `ist_offen`: **`bis` gilt nur noch als Lese-Altbestand**, eine alte
  Frist darf nicht rückwirkend aufgehen — ein Eintrag mit abgelaufenem `bis`
  bleibt `positivliste` und die Prüfung sagt „abgelaufen (Altbestand mit
  Frist)“. Die Web-Tür (`freigaben.js`) hat statt der Dauerwahl einen
  Erinnerungsabstand und zeigt „offen — seit 10 min, erinnert alle 5 min“
  statt „läuft ab in …“; Telegram: `/frei <werkzeug>` öffnet, `/frei
  <werkzeug> aus` schließt, eine Dauer (`30m`) wird **abgelehnt** mit Grund
  statt still umgedeutet. `rust/gegenprobe-freigaben.sh` auf 9 Mutationen
  erweitert; der JS-Test heißt jetzt `tests/js/freigaben_anzeige.mjs`
  (21 Punkte, Gegenprobe 5 Mutationen) — ein Name mit „Restzeit“ hätte
  gelogen.
- **Die Klammer läuft bei jedem echten Lauf — das Update-Gesicht ist damit
  immer zu sehen** (13.11., Vorgabe smilez). `klammer_noetig()` ist weg: Der
  Installer hält die Dienste nicht mehr nur an, wenn sich der Quellstand
  geändert hat, sondern **immer** (Ausnahme bleiben `--dry-run`, `--check`,
  `--list` und `--hardware`, wo ein Anhalten nichts ändern kann oder den
  wartenden Dienst träfe). Damit erscheint das Update-Gesicht und der
  Fortschrittsbalken bei jedem Lauf, und keine Datei wird mehr unter einem
  laufenden Dienst ersetzt. Anlass war ein Gerätelauf, bei dem der Installer
  **aus `source/` heraus** gestartet wurde (Startbaum == Ziel): Der Lauf galt
  als „Kein neuer Stand, nichts wird angefasst“, zeigte kein Gesicht, hielt
  nichts an — und Schritt 55 ersetzte das Binary trotzdem, mit Neustart des
  laufenden Gateways. Neuer Test `installer/tests/test-klammer-lauf.sh` (14
  Prüfpunkte, eigenes systemctl mit Zustand, echter Sitzungs-Socket, der das
  Gesicht mitprotokolliert) und `counter-check-klammer.sh` mit drei
  Verfälschungen (6 Prüfpunkte, alle rot an der erwarteten Stelle).
- **Das Tailnet hat jetzt eine Oberfläche und einen Telegram-Befehl** (13.11.):
  neues Modul **„Netz“** (`netz.js`, Rechte `netz-lesen`/`netz-schreiben`) mit
  Zustand, Peer-Zahl und einem Schalter „Tailnet ein-/ausschalten“; dazu
  `/tailscale` (zeigen), `/tailscale an|aus` (schalten) in Telegram. Beide Wege
  gehen über denselben Dienst und damit über dieselbe **Freigabe `tailscale`** —
  die Oberfläche entscheidet nicht selbst. Test
  `web::tests::das_netz_modul_braucht_seine_rechte` (403 ohne Modul, 403 fürs
  Schalten ohne `netz-schreiben`, „nicht freigegeben“ mit Recht aber ohne
  Freigabe) und vier Fälle in der Telegram-Auswertung.
- **Das Tailnet lässt sich jetzt auch schalten** (13.11., nach dem Pi-Einbau):
  Der Gateway-Nutzer ist auf dem Pi **`operator`** von `tailscaled`
  (`tailscale set --operator=chimera-gateway`, Entscheidung smilez) — damit darf
  Chimera den Knoten nicht nur lesen, sondern **an- und abschalten**. Neu:
  `tailscale::steuern` + Op `tailscale_steuern` (`an`, `aus`, `status`), das
  über `tailscale up`/`down` geht und **nicht** über `POST /localapi/v0/prefs`
  (ein Teil-Prefs-POST kann andere Einstellungen auf Vorgaben zurückwerfen).
  Der Aufruf hängt an der **Freigabe `tailscale`** — ein Knopf, der den
  Netzzugang abschaltet, gehört nicht immer an. Beim Prüfen fiel ein Fehler
  auf: die LocalAPI verlangt den **Host-Kopf `local-tailscaled.sock`**;
  mit `localhost` antwortet sie 403, was wie ein Rechteproblem aussah. Test
  `tailscale::tests::die_anfrage_traegt_den_host_kopf_den_die_localapi_verlangt`
  (Gegenprobe: Host auf `localhost` → rot).
- **Messreste gehören nicht nach `/tmp`** (13.11.): Am Pi lagen 276 MB alter
  Messbäume in `/tmp` — und `/tmp` ist dort eine tmpfs, also RAM. `free`
  meldete 309 MB „benutzt", während alle Prozesse zusammen 36 MB belegten
  (Gateway 1,8 MB, Ausführer 0,6 MB, Python-Dienst 48 MB). Geräumt; Messbäume
  und Zwischenstände gehören nach `/opt/chimera/logs/messungen/<thema>/`
  (Disk), nicht in eine tmpfs, die ein Neustart ohnehin leert. DESIGN,
  Regel 10q.
- **Der Ausführer fragt vor jeder Ausführung die Freigabe** (DESIGN, Regel
  „Freigabe je Werkzeug auf Zeit", **Stufe 3**; entschieden 12.11.: „Gateway
  fragen"): `chimera-sohelper` schickt vor dem Start
  `{"op":"freigabe_pruefen","werkzeug":"run_command","ziel":"<programm>"}` an
  `/run/chimera/gateway.sock`; erst ein „erlaubt" führt aus. Ziel ist der
  **Programmname** (Basename von `argv[0]`, klein), nicht die ganze Zeile.
  **Keine Antwort heißt nicht erlaubt:** ist das Gateway nicht erreichbar,
  läuft nichts, und der Text sagt beides („'ls' ist nicht freigegeben: das
  Gateway ist nicht erreichbar …"). Die harten Regeln (`sudo`, Interpreter,
  Shell-Zeichen, Netzprogramme) bleiben unabhängig — `offen` erlaubt mehr
  Ziele, nicht mehr Programme. Damit `run_command`/`ssh` weiterhin nutzbar
  sind, öffnet der Nutzer sie befristet über `/frei` bzw. das Modul
  `freigaben`; **ohne Freigabe ist der Befehlsstart zu** (das ist die
  Folge der Entscheidung, nicht ein Nebeneffekt). Die Unit bekommt dafür
  `SupplementaryGroups=chimera` (der Socket gehört `chimera-gateway:chimera`,
  0660); `InaccessiblePaths=/opt/chimera/config` bleibt, er liest den
  Zustand nie selbst. Tests: 6 in `chimera-sohelper` (Zielname, angefragte
  Form, kein Gateway → nichts läuft, Ablehnung → nichts läuft, Freigabe →
  läuft, harte Regeln bei Freigabe), `test_tools_socket` 26 (u. a. „ohne
  Gateway wird nichts ausgeführt"), `test_sohelper_gleichheit` 45 mit
  Gateway-Attrappe; `counter-check-sohelper.sh` prüft die verlorene Gruppe.
  **Am Gerät belegt** (Stand `02fb472`, 13 Module ohne Fehler): ohne Freigabe
  `'ls' ist nicht freigegeben: keine Freigabe eingetragen`, mit Zeitfreigabe
  läuft `ls` (über den Socket als Nutzer `chimera`, also über die neue
  Gruppe), `sudo` bleibt gesperrt („'sudo' ist gesperrt"), Protokoll mit drei
  Zeilen. Dabei aufgefallen und behoben: der CI-Gleichheitstest nahm das
  **eingecheckte** Binary statt des frisch gebauten — er baut es jetzt selbst
  (`02fb472`).
  **Damals offen:** `ssh` hatte keinen Aufrufer (Netzprogramme lehnt der
  Ausführer ab) — erledigt am 12.11. mit `op: ssh` und der
  Deskriptor-Übergabe (`bbb8e1d`); der Freigabe-Eintrag wirkt jetzt.
- **`OLLAMA_MODEL` entfällt** (smilez, 11.11.): `provider/gateway.py` liest
  die Umgebung nicht mehr, sondern schickt ohne eigene Wahl ein leeres
  Modell — das Gateway entscheidet. `provider/setup.py` nimmt die Wahl des
  Gateways statt der Zahl im Modellnamen (`_size_of` bleibt nur für
  Anbieter, die keine Wahl melden). `SERVICE_ENV_NAMEN` im Installer ist
  leer: eine Einstellung, die aussieht wie ein Schalter und keiner ist,
  gehört nicht in die Umgebung des Dienstes.
- **Der Agent führt nichts mehr selbst aus** (`src/chimera/agent/sohelper.py`,
  `tools.py`): `run_command`, `read_file`, `write_file` und `list_dir` gehen
  als eine JSON-Zeile an den Socket des Ausführers; geprüft und ausgeführt
  wird dort. **Kein Rückfall:** Ist er nicht erreichbar, wird nichts getan
  und der Grund genannt („Der Ausführer ist nicht erreichbar (…). Es wurde
  nichts ausgeführt."). Die Texte bleiben dieselben wie bisher
  („Abgelehnt: …"), damit das Modell keinen Unterschied sieht. `set_face`
  bleibt im Dienst (Anzeige, kein Programmstart).
  `tests/test_tools_socket.py` prüft, dass `tools.py` **kein `subprocess`
  mehr kennt** (sonst gäbe es einen zweiten Weg) und dass die Anfragen so
  über den Draht gehen, wie der Ausführer sie erwartet;
  `tests/gegenprobe_tools_socket.py` macht die Zusage rot, wenn jemand den
  zweiten Weg zurückholt (Import, Selbstlesen, verschluckter Fehler).
- **`chimera-sohelper` kennt `--version` und `--ping`:** dieselbe Form wie
  beim Gateway (`chimera-sohelper <VERSION>`), damit Ablage und Installer
  am Programm selbst prüfen können statt am Exitcode von systemctl.
- **Modul 55 legt beide Rust-Binaries ab** (`chimera-gateway` **und**
  `chimera-sohelper`); die Prüfung (Prüfsumme, Architektur, Laufprobe,
  fremde Datei, Manifest) steht in `installer/lib/binary.sh` und wird von
  Schritt 99-sohelper mitbenutzt. Fehlt eines der beiden, ist das ein
  Befund (rc 1); das andere wird trotzdem abgelegt.
- **Gateway-Binary neu gebaut und abgelegt** (nach 2.3a): `gateway/chimera-gateway-aarch64`
  stammt jetzt aus dem CI-Lauf zu `cba71db` (Prüfsumme `e57433ad…`,
  `rust/`-Baum `068fecc3…`, Version `0.1.0-pre`), gelegt von
  `tools/gateway-binary.sh`. Belegt über den Socket statt über den Quelltext:
  die neue Fassung antwortet auf `{"op":"katalog_lesen","id":"ollama"}` mit
  `{"ok":true,…}`, die alte (`fa7edfb`, Gegenprobe) mit `op_unbekannt`. Damit
  bekommt der Dienst das gemessene Kontextfenster statt des Vorgabewerts.
- **Drei Regeln nachgeschärft** (Review 11.11., nur Blaupause): Der
  Cache eines Laufs beantwortet nur die Frage, die gestellt wurde
  (`--bereich netz` hört nicht auf ein globales „ok"), eine Reparatur läuft
  zur Zeit (`state/mojo.lock`, nicht blockierend), `context_window` kommt aus
  der Serverabfrage statt aus einer Konstante, und atomares Schreiben heißt
  jetzt vollständig: eindeutiger Sidecar-Name je Schreiber, `fsync` vor dem
  Umbenennen, `copymode` für bestehende Rechte.
- **`docs/INSTALLER.md`: das HAT-EEPROM gibt es auf unserem Board nicht**
  (gemessen 6.11., `HARDWARE.md`/`DISPLAYS.md`): kein
  `/proc/device-tree/hat/`, nur die ES8389-Fassung trägt eines. Die Revision
  bleibt physisch zu prüfen.
- **`docs/CLI.md`: zwei Dateien, zwei Leser** — die `.env` liest nur das
  Gateway (`root:chimera-gateway` 0640), der Dienst liest `config/dienst.env`
  (heute nur `OLLAMA_MODEL`). `OLLAMA_API_BASE` ist damit eindeutig eine
  Gateway-Einstellung.
- **Das Gateway ordnet ausgehende Ziele ein** (DESIGN 5n): `ip_im_lan` gilt
  künftig auch für ausgehende Verbindungen, geprüft wird die aufgelöste
  Adresse und jeder Sprung. Lokal und LAN ohne Rückfrage, Internet nur für
  eingetragene Anbieter; eine neue Adresse wird einmal zurückgefragt. Damit
  gehen Display und Sprachmodell über dasselbe Tor wie alles andere.
- **Gedächtnis: keine Verdichtung per Modell mehr** (DESIGN 8c): Monats- und
  Jahresordner statt Zusammenfassung, Wegweiser-Datei mit Sprungmarken
  (`## JJJJ-Www`), erzeugt im Harness aus Überschriften, Zeitstempeln,
  offenen Punkten und Entscheidungen — ohne Tokens, ohne erfundene Prosa. Im
  Kontext steht die aktuelle Woche, ältere Einträge holt `erinnern`.
- **ACP: das Display ist verleihbar** (DESIGN „ACP“ Punkt 10) — Ergänzung,
  keine Umwidmung: Ein gekoppeltes Gerät spricht dasselbe Display an
  (vorhandene Moods, Status), mit eigener Kennung und ohne Werkzeuge.
- **Der Agent-Dienst hat kein Netz mehr und liest die `.env` nicht**
  (DESIGN 5n, Verschärfung; smilez 10.11./11.11.). Die Unit trägt
  `IPAddressDeny=any` und lädt statt der `.env` eine eigene
  `config/dienst.env`, die der Installer aus einer Erlaubnisliste schreibt
  (`OLLAMA_MODEL` — kein Geheimnis). Grund: systemd liest
  `EnvironmentFile=` als root und reicht die Werte an den Prozess durch;
  eine für den Dienst unlesbare `.env` stünde trotzdem in seiner Umgebung.
  Die `.env` gehört jetzt `root:chimera-gateway` — gesetzt in Schritt 99, weil
  der Nutzer erst dort entsteht (in Schritt 98 wäre der `chown` ein stiller
  Fehlschlag). `provider/setup.py` hat keinen Rückfall mehr auf den
  direkten Weg: Ohne Gateway ist Ollama „nicht verfügbar", und das
  Protokoll sagt warum. **Am chimera-pi belegt:** `IPAddressDeny=::/0
  0.0.0.0/0`, Unit laedt nur `dienst.env` und `anzeige.env`, `.env` gehoert
  `root:chimera-gateway`, keine Schluesselnamen mehr in der Umgebung des
  Dienstes, Socket antwortet, keine TCP-Sockets, 12 Module ohne Fehler,
  `NRestarts=0`, beide Dienste aktiv.
- **Schritt 55 nimmt das Binary aus dem Startbaum, nicht aus einem
  Prerelease.** Kein Netz, kein Commit, kein `state/quelle-commit` mehr: Er
  prüft die `.sha256`-Datei daneben, die Architektur, startet das Binary und
  vergleicht `--version` mit der `VERSION` der Quelle, dann legt er es ab.
  Ist der `rust/`-Baum im Startbaum neuer als der, aus dem das Binary gebaut
  wurde, steht das im Protokoll — **ohne Befund** (smilez, 10.11.: „ja"),
  denn zwischen zwei Fassungen ist das der Normalfall. Fehlt das Binary im
  Startbaum, ist das ein Befund (rc 1) mit Hinweis, wohin es gehört.
  `CHIMERA_RUST_URL` entfällt (der Schritt holt nichts nach),
  `CHIMERA_RUST_LOKAL` bleibt für selbst gebaute Binaries. Tests neu:
  `test-rust.sh` 77 Prüfungen, `counter-check-rust.sh` 12 Mutationen, beide
  unter sh, dash und BusyBox grün.
- **Blaupause: Das Gateway-Binary bekommt einen festen Namen und kommt aus
  dem Startbaum** (smilez, 10.11.; DESIGN Regel 14). Bisher sucht Schritt 55
  ein Prerelease `rust-<Commit>` — der Name wechselt mit jedem Commit, und
  eine frische Installation aus einem Zip bekäme gar kein Gateway.
  Entschieden: fester Name, Bau für jedes Release und bei Bedarf für
  Tests auf der Hardware, ein Zip bringt sein Binary mit. Nur Design und Roadmap —
  gebaut ist nichts. Das Binary liegt künftig als Datei im Repo
  (ZIP-Shipping: Repo als Zip holen, auf dem Pi entpacken, daraus
  installieren), abgelegt von einem CI-Lauf oder mit einem Commit; offen
  sind Ort und Dateiname.
- **Blaupause: Modellwahl nach dem Vorbild des eigenen Forks von
  openclawgotchi** (smilez, 10.11.; DESIGN 5n): gespeicherte Wahl, eine
  Stelle für die Auflösung, nur Modelle mit `tools`. Der Abgleich nennt,
  was Chimera davon schon hat (Adresse beim Gateway, Platzhalter, Katalog
  mit `tools`) und was fehlt (gespeicherte Wahl, Frage im Installer).
- **Blaupause: Regel 10g bekräftigt** (smilez, 10.11.): erst nachsehen, was
  da ist, was die Änderung berührt und wo sie anknüpft; mit der Blaupause
  vergleichen, bevor gebaut wird. Die Reihenfolge der Sicherheitsarbeit
  (Sperre, Ausführer, Claude ins Gateway mit Schwärzung, übrige Tore) ist
  genehmigt und steht in der ROADMAP.
- **Blaupause: Der Einstieg des Installers wird eine `.sh`** (smilez,
  10.11.): Der Nutzer ruft ihn aus seinem Betriebssystem auf. Heute heißen
  die Einstiege `installer/chimera-install` und
  `uninstaller/chimera-uninstall`, ohne Endung. Nur Design (Regel
  „Installerhelfer“) und Roadmap (Phase 8). Gebaut ist danach der Einstieg
  `chimera-installer.sh` (siehe „Hinzugefügt“); die inneren Dateien heißen
  weiter wie bisher.
- **Blaupause: Bauplan für die Sperre des Agent-Dienstes** (DESIGN 5n,
  „Bauplan, Stufe 1“): jede berührte Stelle mit Ist und Soll, dazu der
  Vorrang von Regel 5l bei der `.env` — drei Stellen im Design und der
  Installer sagen noch, der Agent lese sie.
- **Blaupause: Regel 5n verschärft — Netz ausschließlich über das Gateway,
  ohne Rückfall.** Vorgabe smilez (10.11.): Alles, was Chimera tut und Netz
  braucht, geht über das Gateway, und nur wenn dessen Tore den Aufruf
  durchlassen (feste Regeln, kein Modell). Neu im Design: kein direkter Weg
  aus dem Dienst mehr, auch nicht als Rückfall; die Unit des Dienstes lädt
  die `.env` nicht (Dateirechte genügen nicht, systemd reicht die Werte
  durch); der Ausführer hat nie Netz. Dazu der am Pi gemessene Stand: Die
  Unit trägt keine Netzsperre, ein Prozess unter dem Nutzer `chimera`
  erreicht Internet und LAN, die Namen der Zugänge stehen in der Umgebung
  des Dienstes. `provider/` und `bot/telegram.py` bleiben, gehen aber selbst
  durch das Gateway. Alle Tore liegen am Gateway: zu den heutigen kommen
  die Schwärzung vor der Cloud, eine Positivliste für `web_abruf` und die
  Rückfrage beim Nutzer. Nur Design und Roadmap — nichts davon ist gebaut.
- **ACP-Bibliothek gemessen und verworfen: der Mindestumfang wird selbst
  gebaut.** Die Rust-Crate `agent-client-protocol` (3.6.0 und 5.0.0) gegen
  denselben JSON-RPC-Zeilenrahmen mit `serde_json` — gleiche Arbeit, gleiche
  Antworten: 2,07 MB gegen 516 kB Binärdatei, 5 034 ms gegen 370 ms für
  20 000 Anfragen, 984 kB und 10 Fäden gegen 424 kB und einen Faden, 105 ms
  gegen 26 ms bis zur ersten Antwort. Die Crate brächte `tokio` mit, das
  Gateway läuft ohne Laufzeit; sie bleibt Referenz für die Feldnamen, nicht
  Abhängigkeit. Bericht samt Grenzen der Messung (nur `initialize`, nicht das
  Streaming) in `docs/messungen/2026-11-06-acp-bibliothek.md`.
- **Platzprüfung vor dem Snapshot rechnet den Bedarf, statt einen Richtwert zu
  prüfen** (`neustart.rs`, `platzbedarf_mb`). Bisher galt „100 MB frei" als
  Bedingung — auch für einen Snapshot von 200 MB. Jetzt zählt die Summe der
  zu sichernden Dateien, **doppelt** (der neue Snapshot und das Archiv des
  vorherigen liegen kurzzeitig beide auf der Karte), mit 100 MB als
  Untergrenze für den Fall, dass eine Größe nicht lesbar ist. Die Meldung
  nennt Zahl, Bedarf und Herkunft. Tests: 60-MB-Datei → 120 MB Bedarf,
  kleine Dateien → Untergrenze, unlesbare Datei → Bedarf unbekannt, 110 MB
  frei für 60 MB Dateien → kein Snapshot (Gegenprobe: Faktor 1 → genau diese
  zwei Tests rot).
- **Python-Abhängigkeiten werden bei jedem Lauf aufgefrischt — kein Lock.**
  Vorgabe smilez (5.11.): *immer die neueste Fassung, die mit allem anderen
  kompatibel ist.* Ein Abhängigkeit kann vor dem ersten Installerlauf auf dem
  Gerät liegen und dabei veraltet sein; „läuft, also nichts zu tun" hieße,
  eine geschlossene Sicherheitslücke nie einzusammeln. `--upgrade` ist damit
  Vorgabe in `pydep_holen` (`CHIMERA_PIP_UPGRADE=aus` schaltet es ab), und
  Modul 50 endet nicht mehr vorzeitig mit „bereit", wenn die Umgebung steht.
  Ablauf: `pip freeze` nach `state/python-stand.txt` → auffrischen →
  Nachweis → bei Bruch den gesicherten Stand zurückspielen (erst dann wird
  die Sicherung überschrieben; andersherum rollt der Rückfall auf den
  kaputten Stand — der neue Test hat genau das gefunden). Ohne Netz keine
  Warte-Schleife, solange die Umgebung vollständig ist (Auffrischung, kein
  Herstellen). `uv pip compile` als Lock ist damit **verworfen**: Es friert
  Fassungen ein und liefert Updates erst beim Neukompilieren. Gemessen am Pi:
  die Auffrischprüfung kostet 888 ms („Would make no changes").
  Tests `test-python-env.sh` 63 ok (Stand-Sicherung, „Fassungen
  unverändert", Bruch → Rückfall → Umgebung wieder messbar; Gegenprobe ohne
  die Prüfung nach der Änderung → kein Rückfall, Mutation per `cmp` belegt),
  `test-uv.sh` 28 ok (Vorgabe `--upgrade`, Schalter aus).
- **uv für Modul 50 eingeführt und am Pi gemessen**
  (`docs/messungen/2026-11-05-vorab-laden-und-uv.md`). Je Lauf kalt
  (venv, pip-/uv-Cache weg), sieben Läufe: ohne uv 82–85 s in Modul 50
  (Gesamt 107–126 s), mit uv 53–58 s (Gesamt 79–81 s) — **uv spart rund
  30 s**. uv liegt in einem eigenen Werkzeug-venv (`/opt/chimera/tools/uv`),
  wird nur angelegt, wenn es fehlt, und hat eine harte Zeitgrenze
  (`CHIMERA_UV_FRIST`, 600 s); scheitert es, geht derselbe Abruf über pip.
  Achtung auf die Lehre aus der Messreihe: `uv pip download` gibt es nicht,
  und Holen ohne Installieren kann nur pip.
- **`CHIMERA_UV` geht jetzt an den Helfer** (`HELFER_UMGEBUNG`). Vorher
  erreichte ein gesetzter Schalter den Lauf nicht — beim Messen aufgefallen,
  weil `CHIMERA_UV=aus` trotzdem uv benutzte. Dabei ein zweiter Fehler:
  `pydep_holen` fragte nur nach dem uv-Binary, nicht nach dem Schalter;
  `CHIMERA_UV=aus` schaltete damit nur das Anlegen ab. Test `test-uv.sh`
  erweitert (uv wird bei `=aus` nicht benutzt, pip übernimmt), Gegenprobe rot.
- **Der Snapshot vor einem Neustart ist ein Verzeichnis, kein Archiv**
  (`state/mojo-snapshot/` mit `stand.tsv` und den Kopien unter ihrer Nummer).
  Zurückrollen ist damit ein Kopieren mit Prüfsummenvergleich — kein
  Entpacken, keine Abhängigkeit von einem Packprogramm. `DESIGN` nennt jetzt
  auch die Marker-Felder `grund` und `befunde`: der zweite Lauf kennt den
  Bericht des ersten nicht mehr.
- **Herkunft um die PiSugar-Repos erweitert** (`HERKUNFT `docs/HERKUNFT.md`, Abschnitt „PiSugar Whisplay"`): Lizenzgrenze
  je Teilbaum, der Stand unseres Treiber-Nachbaus gegen den heutigen
  Upstream (nur Joystick, Pull-up und MangoPi sind dazugekommen), und die
  vier Sprachmuster, die nachgebaut werden statt kopiert. Ergebnis in
  `ROADMAP`: Energie-VAD mit nachgeführtem Geräuschpegel, Satzstrom-TTS,
  ALSA-Besitz, `dmix`/`dsnoop`, eigene Lautstärkekurve, Gesten der Taste.
- **Unbekannte Boards brechen den Installer nicht mehr ab** (Regel 10k).
  Unbekannt heißt ungetestet, nicht unvereinbar: Wer Chimera auf einem
  Pi 4 versuchen will, darf das nach einer ehrlichen Warnung und einer
  bewussten Bestätigung. Was weiterhin **nicht** passiert, ist ein
  geratenes Overlay in der Bootkonfiguration — dieser eine Schritt kostet
  bei einem Gerät ohne Bildschirm den Ausbau der SD-Karte. Ohne Profil
  laufen die boardunabhängigen Module, die bootnahen melden sich ab.
  Exitcode 1 heißt jetzt „kein Profil, läuft weiter", 2 „niemand hat
  zugestimmt"; nicht-interaktiv braucht es `CHIMERA_ASSUME_YES=1`.
- Die CPU-Temperatur wird über eine Instanzeigenschaft gelesen, nicht über
  eine Modulkonstante — auf dem Radxa heißt die Zone anders als auf dem Pi
  (Regel 10c).
- **`docs/DESIGN.md`, Abschnitt „Keine Secrets im Repo" verschärft und als Regel 13a gefasst:** Vor jedem Push läuft eine
  Prüfung auf Geheimnisse und Personenbezug, und sie belegt vorher, dass
  sie überhaupt etwas finden kann. Hinzugekommen in der Liste des
  Unerwünschten: private IP-Adressen, MAC-Adressen, Heimnetz-Hostnamen,
  private Mailadressen. Das Prüfwerkzeug selbst bleibt außerhalb des
  Repos — es nennt die Muster und damit die Form der geschützten Werte.
- **Installer:** Ein Zeichner je Lauf, der den Selbstneustart übersteht und vom neuen Prozess übernommen wird.
- **Anzeige:** Nur Schritt 40 gibt das Panel frei — und auch nur, wenn er die Anzeige wirklich prüfen muss. Das Display bleibt dadurch hell.
- **Anzeige:** Der bisherige Ausdruck `TALK` (Ohr, gerader Mund, Blick zur Seite) heißt jetzt `LISTEN` und gehört dem Zustand „hört zu“; das bisherige lächelnde `LISTEN` heißt `IDLE` und ist der Ruhezustand. Die Bibliothek hat 42 Ausdrücke.
- **Gateway:** `anbieter_speichern` nimmt die Adresse von der Ablehnungsliste der Netzsuche, wenn der Nutzer einen entfernten Server wieder hinzufügt.
- **Installer:** `manifest_init` setzt `state/` nur noch beim Anlegen auf 700 und überschreibt spätere Rechte nicht mehr.
- **Anzeige:** `chimera.display.panel` ist nur noch die Fassade; welche
  Anzeige geöffnet wird, sagt `CHIMERA_ANZEIGE` bzw. `state/anzeige`, der
  Dienst erkennt nicht mehr selbst. Läuft er blind, steht der Grund in der
  Statuszeile.
- **Installer:** `lib/display.sh` liest `display.json` des Anzeigemoduls
  statt einer eigenen Tabelle; Schritt 40 richtet nur noch den Ton über
  den Herstellerinstaller ein, das Panel braucht ihn nicht mehr.
- **Installer:** Zeilen an der Bootkonfiguration werden atomar
  geschrieben statt per `>>` angehaengt.
- **Installer:** Geprueftes Anlegen von Zwischendateien in Schritt 20;
  ein unbrauchbares `TMPDIR` bricht BENANNT ab statt still weiterzulaufen.
- **Installer:** Kernelfassung kommt aus `kernel_version()`; die
  Fallback-Falle (`read_file … || uname -r`) ist behoben.
- **Installer:** Die Verdrahtungsdatei `chimera.pth` steht als Art
  `datei` (mit Pruefsumme) im Manifest, nicht mehr als `verzeich`.
- **Tests:** Die Testsuite richtet ihr Arbeitsverzeichnis selbst ein und
  haengt nicht mehr an einem bestimmten `TMPDIR`.
- **Anzeige:** numpy wird erst beim ersten Bild geladen; die Anzeige-Abfragen
  des Installers (Profil, Erkennung, Ton, Mikrofon) starten schneller.
- **Installer:** Der Abgleich beim Start dauert weniger als halb so lange;
  der Dienst startet entsprechend früher.
- **Installer:** Der Nachweis der Python-Umgebung sucht nicht mehr im Netz
  nach Anbietern und öffnet das Panel nicht mehr.
- **Installer:** Modul 55 verlangt kein neues Binary, wenn der `rust/-Baum`
  unverändert ist. `state/rust-stand` hält Commit, Hash des Baums und
  Version fest; bei Gleichheit bleibt das vorhandene Binary liegen
  (`Rust unverändert seit <commit>`) — ohne Netz, ohne Befund, ohne
  CI-Build. Geprüft werden dabei Prüfsumme, Lauf und Version; ein
  geänderter Baum oder eine neue `VERSION` hebt es auf. Anlass: Jeder
  Doku-Commit erzeugte einen Befund und einen unnötigen CI-Build.
- **Der Installer ist der einzige Weg auf ein Gerät** (DESIGN Regel 13):
  Zuordnung „Changelog-Bereich → Modul" in `docs/INSTALLER.md`, Abschnitt „Was welches Modul aus dem Changelog einspielt", neues
  Werkzeug `tools/abgleich.sh` vergleicht Quellbaum, eingespielten Stand
  und `state/quelle-commit`. Anlass: vier Commits lagen nur per `scp` in
  `productive/code` und wurden beim nächsten Boot-Abgleich zurückgerollt.
- **Installer: die Klammer greift nur bei echter Änderung** — unveränderter
  Quellstand und erfüllte Abhängigkeiten lassen die Dienste weiterlaufen;
  nichts wird angefasst, nichts angehalten.
- **Installer: zram wird nur noch angelegt, wenn es fehlt.** Läuft es, bleibt
  der Speicherschritt ganz aus — kein `swapoff -a`, kein Dateischritt, keine
  Änderung der Konfiguration.
- **Installer: der abgekoppelte Helfer hat einen Laufzettel**
  (`/run/chimera-installhelper.status`). Die transiente Unit lässt sich über
  `systemctl` nicht abfragen („Failed to open /run/systemd/transient/…") und
  läuft trotzdem; der Zustand wird deshalb neben der Unit geführt, statt aus
  ihr gelesen.
- **Installer: `write_atomic` übernimmt neben den Rechten auch Besitzer und
  Gruppe** des Originals (`chown --reference`) — eine ersetzte Datei behält
  damit ihre Zugehörigkeit, auch wenn sie als root geschrieben wird.
- **Anbieter: `Connector` kennt jetzt `supports_tools`, `context_window`,
  `supports_streaming`, `cost_class` und `access`** — die Wahl eines Ziels
  entscheidet über Eigenschaften, nicht über einen Namen.
- **Installerschritt 50 installiert Python-Abhaengigkeiten ohne `--upgrade`.**
  `pydep_ensure` uebergibt pip nur die *nicht erfuellten* Anforderungen
  (fehlend oder zu alt). Mit `--upgrade` haette pip auch eine *genuegende*
  Fassung auf die jeweils neueste gehoben — ohne bleibt die erfuellte stehen.
  Getestet mit `test-python-env.sh` (50 ok, auch der Fall „zu altes numpy im
  Angebot"), also keine Verhaltensaenderung an einer Messstelle: pip
  installiert eine unerfuellte Anforderung ohnehin. Ehrlich dazu: Der
  beobachtete Fall `numpy 2.5.4` statt `1.26.4` kam **nicht** von `--upgrade`,
  sondern von der Anforderung ohne Obergrenze (`numpy>=1.26`) — das steht als
  offener Punkt in der Roadmap.
- **`installer/tests/test-python-env.sh` laeuft ohne Netz.** Pillow und numpy
  kommen aus Attrappen-Wheels, die der Test mit `tests/fake-wheel.py` selbst
  baut (`PIP_NO_INDEX=1`, `PIP_FIND_LINKS`); auch `pip install --upgrade pip`
  findet nichts und scheitert folgenlos. Anlass: Der Test holte die echten
  Pakete von PyPI — im Sandbox wurde der Lauf dabei abgeschossen, und das
  Ergebnis hing davon ab, ob und wie schnell der Rechner Internet hat.
  **Belegt:** mit vergiftetem Proxy (`http_proxy=http://127.0.0.1:9`) 50 ok,
  0 fehlgeschlagen, unter dash und BusyBox. Die Attrappen tragen nur Metadaten
  und ein leeres Modul; deshalb prueft der Test Anzeigemodule ueber die
  Registry (`panel_klasse`) statt durch Zeichnen, und `--pruefen` meldet
  „Gesicht: Baustein fehlt (PIL)" als Auskunft, nicht als Fehler.
- **CI: Der Rust-Job laeuft nur noch, wenn sich am Binary etwas aendert.**
  Er liegt jetzt in `.github/workflows/rust.yml` mit Pfadfilter (`rust/**`,
  `VERSION`, die Workflow-Datei selbst) statt in `tests.yml`. Anlass: Jeder
  Doku-Commit startete einen arm64-Runner, baute `cargo test`, `cargo deny`
  und das Release-Binary und legte ein Artefakt ab — fuer ein Ergebnis, das
  im Voraus feststand (Modul 55 haelt ueber `state/rust-stand` ohnehin
  still). Die Auswahl trifft GitHub **vor** dem Start des Runners; ein
  Vorschalt-Job haette ihn schon bezahlt. `VERSION` gehoert in den Filter,
  weil das Binary seine Version traegt. Weil ein Lauf damit immer eine echte
  Aenderung ist, veroeffentlicht er das Prerelease `rust-<commit>` jetzt
  direkt (vorher an `workflow_dispatch` gebunden, sodass nach jedem
  Rust-Commit von Hand nachgestossen werden musste und der Job zweimal
  baute). Von Hand bleibt `gh workflow run rust.yml --ref entwicklung`.
- **Dokumentation: Verweise nennen den Abschnitt beim Namen.** 113
  Paragrafenverweise in sieben Dokumenten, im Quelltext und in den Werkzeugen
  zeigen auf Abschnittsnamen statt auf `§9` („`docs/INSTALLER.md`, Abschnitt
  „Was welches Modul aus dem Changelog einspielt""). Im Repo steht kein `§`
  mehr; `tests/test_regelnamen.py` hält neue Nummern fern.
- **Der zweite Reparaturlauf wartet, statt auszufallen** (smilez, 11.11.):
  Ist `state/mojo.lock` belegt, wartet `--miracle` bis zu fünf Minuten
  (`CHIMERA_MOJO_FRIST`) und kommt danach dran. Nach dem Warten wird **frisch
  gemessen** — der Oracle-Cache wird nicht befragt, weil die Befunde von
  vorhin überholt sind. Erst wenn die Sperre nach der Frist noch belegt ist,
  endet der Lauf mit 75. Tests: warten bis frei, aufgeben nach Frist,
  Gegenprobe (nicht warten → rot). 266 Tests grün.
- **Modul „Fernzugriff" kann einen Host zur Aufnahme anlegen** (13.11.): neues
  Häkchen „zur Aufnahme anlegen" (setzt `aufnahme: true`, Hostschlüssel bleibt
  leer); nach dem Hinterlegen des Passworts wird die Karte **neu aufgebaut**,
  damit „Jetzt aufnehmen" überhaupt entsteht (vorher blieb der Knopf aus, weil
  er an `geheim` hängt und nur beim Neuaufbau entsteht). Am echten Browser
  belegt: Formular legt den Host an („lokal gespeichert"), Passwortfeld
  hinterlegt das Geheimnis, der Knopf erscheint, der Klick ruft die API auf
  und zeigt deren Antwort im Modul (Fingerabdruck, Zeile, „Eintrag
  bestätigen").
- **Neu-Aufnahme benutzt den vorhandenen Schlüssel** (13.11.): Ist der
  Schlüssel schon da (Ziel neu installiert, `authorized_keys` weg), wird
  derselbe weiterverwendet statt „liegt schon da" abzubrechen. Der Name steht
  je Host in der Tabelle, ein fremdes Paar kann dort nicht landen.

### Entfernt
- **Vorab-Laden im Hintergrund wieder entfernt** (`installer/lib/vorab.sh`,
  `installer/chimera-prefetch`, `installer/tests/test-vorab.sh`, Schalter
  `CHIMERA_PREFETCH_RAD`, `--find-links` auf `state/prefetch/wheels` in
  Modul 50): Sieben kalte Läufe am Pi ergaben **0 s Gewinn**, in einem Lauf
  21 s Verlust (der Abruf nahm Modul 50 die Leitung); nur eine
  Erstinstallation hätte etwas abfangen können, und die ist nicht gemessen.
  Was 0 s bringt und gepflegt werden muss, ist toter Ballast — die
  Begründung und die Messreihe stehen in
  `docs/messungen/2026-11-05-vorab-laden-und-uv.md`. **uv bleibt:** Modul 50
  braucht mit uv 53–58 s statt 82–85 s, über vier Läufe stabil.
- **Anzeige:** Herstellertreiber `whisplay.py` samt `spidev`/`gpiod`/
  `python3-dev` aus dem venv; die Anzeigetypen `st7789` und `epaper` der
  alten Tabelle (kommen als Module `gamepi13` und `epd2in13b` wieder).

### Behoben
- **Ein übersprungener Test galt einer Gegenprobe als „grün"** (30.11.2026, im
  ersten vollen CI-Lauf gefunden). `test_pytest_sammler.py` meldet ohne pytest
  „uebersprungen" und endet mit 0 — seine Gegenprobe sah rc 0 bei jeder
  Verfälschung und meldete „blieb grün", also: sie maß nichts und behauptete
  das Gegenteil. Jetzt bricht sie beim Überspringen ab (rc 2, mit Grund), und
  die CI installiert `pytest` (der Test braucht es).
  Neuer Wächter `tests/test_gegenproben_melden_skip.py`: jede Gegenprobe, deren
  Test überspringen kann, muss „uebersprungen" erkennen — geprüft für alle
  fünf, nachgezogen bei `gegenprobe_rahmen_anmeldung.py`.

- **Eine geänderte Testdatei wählt sich jetzt selbst aus** (30.11.2026, beim
  Nachprüfen der Gegenproben-Reparatur gefunden). Die Auswahl kannte nur die
  *Ziele* eines Tests, nicht den Test selbst: wer eine Gegenprobe reparierte,
  sah sie in der CI **nicht** laufen (gemessen: 0 von 198 ausgewählt). Genau
  der Fall „reparierte Gegenprobe, lief sie auch?" — die Antwort war nein.
  Behoben in `tools/testauswahl.py`; `test_testauswahl.py` prüft es (12 ok),
  `gegenprobe_testauswahl.py` fällt ohne die Zeile (5/5 rot).

- **Neun Gegenproben repariert — sie beweisen wieder etwas** (30.11.2026).
  Alle neun meldeten ihren Befund nicht mehr, weil der Code sich bewegt hatte:
  Anker weg (Einrückung, zweite Bedingung, umbenannte Datei), Prüfpunkt
  umbenannt, oder die Verfälschung traf eine Stelle, die es nicht mehr gab.
  Jede ist nachgezogen und wird wieder erkannt:
  `audio_socket` 3/3 · `ambiente` 4/4 · `gesicht_und_verlauf` 4/4 ·
  `guthaben` 6 ok · `rahmen_anmeldung` 3/3 · `statuszeile` 12 ok ·
  `telegram_modul` 3/3 · `tools_socket` 4 ok · `web_routen` 2/2.
  Die Quarantäne führt nur noch die **drei** Gegenproben, die echte Hardware
  brauchen; der Deckel im Wächter ist von 12 auf 3 gesenkt.
  **Vier Verfälschungen sind entfallen, weil sie nichts brechen KONNTEN** —
  jedes Mal mit Messung und Begründung im Code: `audio_socket` (die Grenze
  prüft die Attrappe des Tests, nicht der echte Schalter), `ambiente` und
  `gesicht_und_verlauf` (die Zusage ist im Code doppelt gesichert, eine Stelle
  zu entfernen ändert nichts), `gesicht_und_verlauf` (fehlt der Ausdruck,
  fällt `set_mood` ohnehin auf IDLE zurück). Eine Verfälschung, die nichts
  brechen kann, ist eine Attrappe.

- **Keine „Schlüssel ohne Anbieter"-Warnung mehr für Ordner** (Fund 29.11.2026,
  gemeldet von smilez mit Screenshot). Im Geheimordner liegen neben den
  Anbieterschlüsseln die Ordner der anderen Subsysteme — `ssh/` (0775) und
  `telegram/` (0755). `schluessel_pruefen` hielt sie für Schlüssel und meldete
  „Schlüssel ohne Anbieter (bleibt liegen)" und „Modus 775 ist offener als
  0600" — beides gelb im Reiter „Anbieter" und „Ollama", wo es nichts über
  Anbieter sagt. Jetzt zählen nur **Dateien**; was ein Ordner an Rechten
  braucht, entscheidet sein Subsystem.
  Beleg: neuer Test `ordner_im_geheimordner_sind_keine_schluessel` mit genau
  diesem Spielfeld; Gegenprobe gemessen — ohne die Dateiprüfung meldet der
  Test exakt die vier Zeilen vom Screenshot.
- **Die Speichergrenze von `tailscaled` ist jetzt Installer-Sache**
  (`31-tailscale`, Gegenstück `31-remove-tailscale`). Sie stand seit heute
  früh von Hand in `/etc/systemd/system/tailscaled.service.d/` — also weg beim
  nächsten Neuaufsetzen. Der Schritt ist **idempotent**: steht der Drop-in mit
  demselben Inhalt, wird weder geschrieben noch `tailscaled` neu gestartet
  (ein Neustart kappt kurz das Tailnet). Ohne `tailscaled` passiert nichts,
  und das wird gesagt. Nach dem Schreiben wird nachgesehen: Dienst läuft *und*
  trägt `GOMEMLIMIT=40MiB` in seiner Umgebung.
  Beleg: `installer/tests/test-tailscale-grenze.sh` 29 ok,
  `counter-check-tailscale-grenze.sh` **4/4 rot** (ohne Einheit trotzdem
  schreiben, nicht idempotent, Nachweis abgeschaltet, Rückbau löscht nicht).
- **`repair_json` schließt, was offen ist** (Befund F2, 04.10.2026,
  abgearbeitet 29.11.). Die feste Suffix-Liste kannte nur zwei Ebenen:
  `{"a": {"b": "c` braucht `"}}` und ergab vorher `{}` — das Werkzeug bekam
  nichts und das Modell erfuhr „nicht lesbar", obwohl der Aufruf bis auf das
  Ende vollständig war. Neu: `_schliessen()` zählt die offenen Klammern und
  ein offenes Anführungszeichen und hängt genau das Fehlende an. Die alte
  Liste bleibt als erster Versuch davor.
  Beleg: `test_agent.py` vier neue Fälle (verschachteltes Objekt, zwei
  Ebenen, offene Liste, Liste im Objekt) — 215 ok.
- **`test_panel.py` misst nicht mehr gegen ein Viertel des Budgets**
  (Befund F3, 04.10.2026). Die Zusage lautet „ein Bild passt in die
  Zielrate"; geprüft wurde `< budget / 4`, eine Zahl ohne Bezug zur Zusage,
  die unter Last flatterte. Jetzt gilt das Budget selbst, die gemessene Zeit
  steht weiter im Text.
- **`pytest` sammelt die Skripte nicht mehr ein** (Befund F5, 04.10.2026).
  `pytest tests` endete mit `INTERNALERROR … SystemExit: 0`, weil die
  Testdateien auf Modulebene `sys.exit()` rufen. Neu: `conftest.py` mit
  `collect_ignore_glob = ["tests/*.py"]` — die Tests sind Skripte, `docs/CI.md`
  sagt das seit jeher, jetzt steht es auch maschinenlesbar da. 64 Dateien
  umzubauen hätte nichts gewonnen. Grenze, die bleibt: `pytest
  tests/test_agent.py` (Datei ausdrücklich genannt) importiert sie weiterhin,
  so arbeitet pytest.
  Beleg: `tests/test_pytest_sammler.py` 6 ok; Gegenprobe
  `tests/gegenprobe_pytest_sammler.py` **3/3 rot** (conftest fehlt, Regel
  leer, falsches Muster → jeweils INTERNALERROR zurück).
- **Die Werkzeugliste kommt aus einer Methode, nicht aus `_tools`**
  (Befund F6a, 04.10.2026): `loop.py:501` griff auf das private Feld der
  Toolbox zu. Neu `Toolbox.specs()`.
- **`run: Callable[..., str]` statt `run: callable`** (Befund F6b): der alte
  Name ist kein Typ, sondern eine eingebaute Funktion — eine Prüfung darauf
  hätte nie angeschlagen.
- **Der Wächter schützt sich selbst** (Befund F6c, 04.10.2026): Geschützt war
  nur `safety.py`. Wer `preflight.py`, `loopguard.py` oder `loop.py`
  schreiben darf, hebelt denselben Wächter eine Datei weiter aus. Jetzt stehen
  alle vier in `Limits.protected` — und in der Rust-Spiegelung.
  Beleg: `test_agent.py` vier neue Prüfungen, Gleichheitstest Python↔Rust
  **55 ok** (drei neue Pfadfälle: beide Seiten lehnen ab, gleicher Text).
- **Was `preflight` repariert, erfährt das Modell** (Befund F1 der Durchsicht
  vom 04.10.2026, abgearbeitet 29.11.). `preflight()` verwarf überzählige
  Felder und flickte abgeschnittenes JSON zusammen — und sagte es niemandem:
  `rep.steps` hatte keinen Leser, der Kommentar „Es wird verworfen und gesagt"
  war falsch. Beim Bauen fiel der größere Teil auf: der **native** Aufrufweg
  (`_fuehre_aus`) lief ganz ohne `preflight` — ein Modell konnte ein Feld
  schicken, das das Werkzeug nicht kennt, oder ein Pflichtfeld weglassen, und
  niemand merkte es. Neu: `preflight_notiert()` gibt die Notizen mit, beide
  Wege laufen durch die Prüfung, und die Notizen hängen als `Hinweis zu den
  Argumenten: …` **an der Werkzeugnachricht** (der Stelle, die das Modell in
  der nächsten Runde sicher liest) plus als `warn`-Schritt im Verlauf.
  Beleg: `tests/test_preflight_notiz.py` 8 ok; `tests/test_agent.py` 204 ok
  (unverändert); Gegenprobe `tests/gegenprobe_preflight_notiz.py` **3/3 rot**
  (Notiz fällt weg, kein `preflight` im nativen Weg, `preflight` notiert
  nichts).
- **Eine Gegenprobe war unbemerkt veraltet** (Folgefund beim Aufräumen,
  29.11.). `tests/gegenprobe_werkzeug_weg.py` prüfte drei Zusagen an Mustern,
  die es seit dem Rückfall vom 15.11. nicht mehr gibt: sie meldeten „Muster
  steht nicht in loop.py" statt „Test blieb grün" — und eine Zusage, deren
  Gegenprobe nicht greift, ist unbewacht. Drei Muster nachgezogen, eine
  Mutation entfallen (die Zusage „zweiter Textaufruf kommt nicht als Text
  durch" wurde am 15.11. bewusst aufgegeben). Jetzt 4/4 rot.
- **Die Sicherheitsschranke prüft Argumente, nicht Zeichenketten**
  (Befund F4 der Durchsicht vom 04.10.2026, abgearbeitet 29.11.). Geprüft
  wurde `bad in command` — deshalb fiel `rm -rf /tmp/foo` unter `rm -rf /`,
  `grep mkfs datei` unter `mkfs`, `echo dd if=` unter `dd if=`, und die
  Meldung nannte ein Muster, das niemand getippt hatte. Jetzt entscheidet das
  **zerlegte Argument** (`safety.gefahr()` und `sohelper::gefahr()`,
  gleiche Texte): `mkfs`-Familie über den Programmnamen, `rm` nur mit `-r`
  **und** `-f` auf `/`, `~` oder `/*`, `dd` nur mit `of=/dev/…`, `chmod -R`
  nur auf die Wurzel, Sperrnamen (`sudo`, `su`, `doas`, `pkexec`) auch als
  Argument (`env sudo …`). Neu dazu: ein Shell-Zeichen **außerhalb von
  Anführungszeichen** wird abgelehnt, auch mitten im Wort — sonst wäre
  `ls; rm -rf /` durchgerutscht, weil `shlex` aus `ls;` ein einziges Wort
  macht. `grep 'a>b' datei` bleibt erlaubt.
  Beleg: `tests/test_agent.py` 204 ok (vier neue Fälle), `cargo test
  chimera-sohelper` 20 ok (zwei neue), `tests/test_sohelper_gleichheit.py`
  **52 ok** — Urteil *und* Text beider Seiten gleich. Gegenprobe gemessen:
  mit wieder eingebautem Teilstring-Filter wird der Python-Test an vier
  Stellen rot und der Gleichheitstest an sechs (u. a. `rm -rf /tmp/foo`:
  „Python nein, Rust ja").
- **Der Installer trägt keine Testreste mehr mit** (29.11.2026). `.pytest_cache`
  stand im Arbeitsbaum, in dem jemand `pytest` laufen ließ, wurde bei jeder
  Kopie weitergetragen (am Pi seit dem 11.10.) und lag auch in
  `/opt/chimera/source`. Er steht jetzt in `_SRC_AUSSCHLUSS`
  (`installer/lib/source.sh`), und `source_aufraeumen()` entfernt ihn samt
  `__pycache__`, `.testtmp` und `*.pyc` aus **bestehenden** Kopien — ohne das
  bliebe der Müll für immer liegen, weil der Hash ihn ignoriert und der
  Installer „nichts zu tun" gemeldet hätte. `logs/` wird bewusst nicht
  angetastet: das ist eine Ausschlussregel für den Quellbaum, kein Müll.
  Beleg: `test-source.sh` 55 ok (vier neue Prüfungen: Hash ignoriert die
  Reste, Aufräumen zählt und löscht sie, zweiter Lauf findet nichts mehr,
  Reste in einer bestehenden `source/` werden beim Lauf entfernt);
  `counter-check-source.sh` 10/10 rot, davon zwei neue Mutationen.
- **Ein dynamisch gelinktes Binary kommt nicht mehr ins Repo** (Fund 27.11.2026,
  bei der Ablage des Ausführers). `cargo build --release` baut in Alpine zwar
  gegen musl, aber **dynamisch** — das läuft auf dem Entwicklungsrechner
  (Alpine *ist* musl) und nicht auf dem Gerät: der Installer am Pi brach mit
  „Binary meldet nichts" ab, im Repo lag ein unbrauchbares Binary. Die
  Laufprobe im Ablege-Werkzeug war grün, weil sie in der falschen Umgebung
  lief. `tools/binary-ablegen.sh` liest jetzt die Programmkopf-Tabelle
  (PT_INTERP, reines BusyBox-`od`) und lehnt ein dynamisches ELF mit dem
  Bauhinweis ab (`RUSTFLAGS='-C target-feature=+crt-static'`).
  Beleg: statisches Binary → abgelegt; `/bin/ls` → abgelehnt.
- **Der Sitzungs-Socket beantwortet einen Fehler in einer Brücke, statt die
  Verbindung zu töten** (gefunden 27.11.2026 beim Testlauf). Die LED-Brücke
  nimmt seit dem 26.11. auch Quelle und Muster an; die Test-Attrappe hatte die
  alte Signatur. Der `TypeError` lief aus der Auftrags-Kette heraus — gefangen
  wurde nur `OSError` —, der Client bekam **keine** Antwort und hielt den
  Dienst für tot (der Test brach mit `'NoneType'` ab, statt den Grund zu
  nennen). Jetzt fängt die Kette jeden Fehler, protokolliert ihn und antwortet
  `"<op>" scheiterte: <Typ>: <Text>`.
  Beleg: `tests/test_sitzung_socket.py` 46 ok.
- **Sieben Testdateien waren seit dem 25.11. rot, ohne dass der Code kaputt
  war** (CI-Lauf 45912631118, der erste Push seit 55 Commits). Vier Dateien
  schrieben die Zahl der Ausdrücke mit **43** fest — seit dem 25.11. sind es
  **46** (`THINKING`, `SPEICHER`, `HITZE`); zwei Stellen erwarteten für
  `denkt` noch `CURIOUS`, obwohl laut Entscheidung vom 25.11. `THINKING` mit
  Denkblase gezeigt wird. Die Zahl kommt jetzt aus
  `data/moods-builtin.json`, geprüft wird, dass beim Laden kein Eintrag
  verloren geht und die zugesagten Namen vorhanden sind.
  Beleg: alle `tests/test_*.py` grün (0 rot), `tools/check-globals.py` sauber.
- **Der Reiter „Telegram“ meldete einen abgelehnten Token als Erfolg** (Befund
  smilez 25.11.: *„ich trage den token richtig ein, es passiert nix … kommt
  nur @?“*): `api()` in `rahmen.html` wirft bei einem HTTP-Fehler **nicht**,
  es gibt `{status, …rumpf}` zurück. Der `catch`-Zweig des Moduls konnte nie
  greifen; `r.bot` war leer und die Seite schrieb „Angenommen: @?“. Dieselbe
  Verwechslung stand in **Löschen**, **Auswahl speichern** und **Absender
  holen** — dort hieß ein Netz- oder Tokenfehler „Keine Absender gefunden —
  schreib dem Bot zuerst“. Neu: `fehlerText(r)` wertet `ok === false`, jeden
  Status ab 400 und ein `fehler`-Feld aus; alle vier Wege zeigen den Grund
  und melden Erfolg nur noch bei Erfolg. Der Token bleibt im Feld stehen,
  solange er nicht angenommen ist.
  Beleg: `tests/test_telegram_modul_js.py` 8 ok,
  `tests/gegenprobe_telegram_modul.py` 2/2 rot (alter Zustand und
  „nur der Status zählt“).
- **Ein abgelehnter Telegram-Token hinterließ keine Spur** (dieselbe
  Meldung): `telegram_einstellung.rs` hatte **keinen** `melden`-Aufruf —
  Formfehler, ein von Telegram abgelehnter Token (`getMe`) und ein
  gescheitertes Ablegen standen nur in der Antwort an den Browser. Verschluckt
  die Oberfläche sie (siehe oben), war der Vorgang unsichtbar. Neu: jede
  dieser drei Stellen meldet (Warnung bzw. Fehler), und ein angenommener
  Token meldet den Bot-Namen als Info. Am Gerät war zu messen: kein
  `config/geheim/telegram/einstellung.json`, `CHIMERA_TELEGRAM_TOKEN` leer im
  `.env` — und im Journal **keine** Zeile dazu, obwohl `telegram.rs` sehr
  wohl meldet. Beleg: Bau ohne Warnung, Testzahl siehe unten.
- **Die eigene Nachricht erschien nicht als Chatblase** (Befund smilez
  15.11.: *„meine Nachricht taucht nicht als chatbubble auf … ich bekomme
  die Antwort“*): Die Blase entstand erst aus dem **Echo** des Dienstes
  (Ereignis `eingabe`). War das Fenster eben erst geöffnet, fiel dieses Echo
  mit dem ersten Abruf des Stroms zusammen — und der gilt als Rückstand und
  wird übersprungen (er ist ja schon im geladenen Verlauf). Jetzt zeigt
  `senden()` die eigene Nachricht **sofort**; das Echo wird an Text erkannt
  und nicht doppelt angezeigt.
- **Der Reiter „Einstellungen“ war leer** (Befund smilez 15.11.: *„ist
  vorhanden, aber leer“*): Die Modulskripte sind klassische Skripte und
  teilen **einen** globalen Namensraum. `anzeige.js` deklariert `const STIL`,
  der neue Reiter deklarierte es auch — ein `SyntaxError`, der das **ganze**
  Skript tötet: `customElements.define` lief nie, `onerror` feuerte nicht
  (die Datei wurde ja geladen), die Fläche blieb stumm leer. Jetzt kapselt
  sich jedes Modul (`(() => { … })();`), `tests/js/module_isolierung.mjs`
  führt alle Module in *einem* Skript aus und prüft jedes Element
  (Gegenprobe rot), und der Rahmen **sagt**, wenn ein Modul sein Element
  nicht definiert.
- **Abgelaufene Sitzung führte nicht zur Anmeldemaske** (smilez 15.11.: *„ich
  muss manuell neu laden, um mich wieder anmelden zu können“*): Reiter ohne
  Abfrage (Status, Einstellungen) merkten das Ablaufen nie. Neu: alle 60 s
  `GET /api/sitzung` (leere Antwort) plus sofortige Prüfung bei
  `visibilitychange`; ein 401 zeigt die Maske und hält den Takt an. Abmelden
  und Maske halten ihn ebenfalls an. **Bewusst schlank:** ein Aufruf je
  Minute, kein zweiter Strom, kein WebSocket.
- **Eine gemessene 0 % wurde als „Einstellung“ gespeichert** (am Pi
  15.11.2026): Beim Ausschalten merkt sich der Schalter die Lautstärke —
  stand der Regler aber schon auf 0 % (weil *wir* ihn ausgeschaltet
  hatten), wurde diese 0 % zur Einstellung. Nach einem Neustart im Aus
  blieb das Gerät beim Einschalten stumm und die gewählte Lautstärke war
  weg. Jetzt gilt: **0 % ist der Aus-Zustand, keine Einstellung** — nicht
  gemerkt, nicht aus der Ablage übernommen; ohne bekannten Wert zeigt die
  Seite die Vorgabe, die ein Einschalten anwenden würde. Test 6g,
  Gegenprobe 4/4.
- **`_amixer` warf die Ausgabe weg** (am Pi gefunden, 15.11.2026): Der Helfer
  gab bei Erfolg `(0, "")` zurück statt `stdout`. Damit war **jede**
  Lautstärkemessung leer — `sget` antwortete sauber, `_prozent` fand nichts,
  die Oberfläche sagte „nicht messbar" und die Ablage blieb leer. Ein
  stiller Erfolg an der gefährlichsten Stelle. Jetzt kommt `p.stdout`
  zurück; Test 6f fährt dafür den **echten** Kindprozess mit einer
  `amixer`-Attrappe im PATH, Gegenprobe 3/3.
- **`amixer -q … sget` schweigt — die Lautstärke war „nicht messbar“**
  (am Pi gemessen 15.11.2026): `-q` gehört nur ans Schreiben. Lesende
  Aufrufe kamen mit rc 0 und **leerer** Ausgabe zurück, `_prozent` fand
  nichts, die Ablage blieb leer — ein stiller Erfolg, der als „keine
  Lautstärke vorhanden“ in der Oberfläche stand. Jetzt lesen alle drei
  Stellen ohne `-q`; die Testattrappe bildet das Gerät nach (mit `-q`
  leere Ausgabe) und die Gegenprobe ist rot (2/2).
- **Chatfenster war nach `ddaf8d0` kaputt** (Befund smilez 15.11.:
  *„die prompt Eingabe klebt oben, den Text kann man nicht mehr lesen"*): Die
  Module liegen seit dem Umbau in `#buehne`, das keine definite Höhe hatte —
  `:host { height:100% }` löste auf `auto` auf, `#flaeche` wurde null Pixel
  hoch. Jetzt trägt der Rahmen eine **Höhenkette** (`main` und `#buehne` als
  Flex-Spalten mit `min-height:0`, Modul mit `flex:1`), und
  `tests/test_rahmen_hoehe.py` hält sie mit Gegenprobe (3/3) fest.

- **Das Lebenszeichen schrieb ins Nichts** (15.11.2026): Die Zustandsdatei
  lag unter `state/` — `root:chimera-gateway`, 0710, der Dienst läuft als
  `chimera`. Ergebnis: bei jedem Takt `[Errno 13] Permission denied`, am Pi
  24 Zeilen in zehn Minuten. Jetzt liegt sie im RuntimeDirectory
  (`/run/chimera/state/lebenszeichen.json`), das dem Dienst gehört, und ein
  Fehlschlag wird **einmal** gemeldet statt alle 10 s. Ein eigenes Blatt
  musste es sein: ein `RuntimeDirectory` wird beim Stoppen gelöscht — mit
  `/run/chimera` in der Liste räumte ein Neustart `gateway.sock` und
  `sitzung.sock` mit weg. Am Gerät belegt (16.11.): Datei liegt unter
  `/run/chimera/state/`, **0** Zeilen „Permission denied" in sechs Stunden.
- **`verlauf.jsonl` nannte keine Werkzeuge** (15.11.2026): `Verlauf.append`
  schrieb nur Rolle und Text. Neu stehen `werkzeuge` (Name + Argumente),
  `werkzeug` und `gedacht` in der Zeile und werden beim Abspielen
  zurückgegeben — außer bei halben Runden (Aufruf ohne Ergebnis), die die
  Schnittstelle ablehnen würde. Belegt: `tests/test_protokoll_werkzeuge.py`
  (12 Fälle, echte Datei), Gegenprobe 5/5 rot; auf dem Gerät läuft der Stand
  aus `20a23a4`, der `e11272e` enthält.
- **DeepSeek im Denkmodus war unbenutzbar** (15.11.2026, am Pi im Journal
  gefunden: `400 "The reasoning_content in the thinking mode must be passed
  back to the API"`, viermal an einem Vormittag): Jede Runde mit
  Werkzeugaufruf brach ab, und der Agent fiel still auf `qwen2.5:14b`
  zurück — niemand sah, dass das eingestellte Modell nie antwortete. Ursache:
  Der Denktext der Assistenznachricht wurde nicht in den Verlauf
  zurückgegeben. Neu führt der Agent ihn neutral als `gedacht` mit; das
  Gateway übersetzt ihn für DeepSeek nach `reasoning_content` und entfernt
  ihn bei Ollama. `Reply.gedacht`, `GatewayAnbieter.letzte_gedacht`.
  Tests `tests/test_denktext_rueckweg.py` (8), Gegenprobe 3/3 rot,
  `rust/gegenprobe-deepseek.sh` jetzt 17 Mutationen, alle rot.
- **Die obere Leiste begann am Gehäuserand** (15.11.2026, smilez: *„von der
  Temperatur in der Infozeile sieht man nur das C … das muss alles etwas nach
  rechts geschoben werden"*): `RAND_LINKS = 24` in
  `display/felder/oben.py` — die Temperatur beginnt jetzt in Spalte 26
  statt 2. Test misst am Bild, dass links davon kein Pixel gesetzt ist.
- **Ein Werkzeugaufruf ohne Codezaun ging als Antwort an den Nutzer** (15.11.2026,
  am Pi belegt): `loop.TEXT_JSON_RE` verlangte einen eingezäunten Codeblock;
  schrieb das Modell `{"name": "set_face", "arguments": {…}}` blank, wurde
  nichts ausgeführt, das JSON stand als Antwort in der Blase und ging **nicht**
  als Ergebnis an das Modell zurück. `textaufrufe()`/`text_bereinigen()`
  erkennen jetzt zusätzlich ein JSON-Objekt am Textanfang — aber nur, wenn der
  Name ein **bekanntes** Werkzeug ist; ein fremder Name bleibt Text.
- **Die Rüge log über den eigenen Code** (15.11.2026): `RUEGE_TEXT_AUFTRAG`
  sagte „Er wurde NICHT ausgeführt", während der Rückfall genau das tut.
  Getrennt in `RUEGE_AUSGEFUEHRT` und `RUEGE_NICHT_AUSGEFUEHRT`; der alte Name
  bleibt als Alias auf „nicht ausgeführt". (Gefunden von der Gegenprobe: die
  bisherige Prüfung war grün, weil das Werkzeug-Ergebnis selbst „es wurde
  nichts ausgeführt" enthält — jetzt wird die Rüge gezielt geprüft.)
- **Nach einer Dauer fiel das Gesicht auf IDLE** (15.11.2026, am Pi gesehen:
  das Modell sagte „das Gesicht bleibt WORK", auf dem Display stand `IDLE`):
  `Face._ablauf` leerte `_agent_mood`, damit fand `wartet` kein Agentengesicht
  mehr. Jetzt wird der **vorherige** Ausdruck zum Agentengesicht; `IDLE`
  bleibt der Fall „der Agent hat noch nichts gewählt".
- **Der Installer hielt das Panel, während er den Dienst startete**
  (15.11.2026, Ursache des dunklen Displays am selben Tag): Der
  Sitzungs-Socket trägt `Service=chimera.service` — schrieb eine geänderte
  Unit den Socket neu, tat das Gateway-Modul `systemctl restart
  chimera-sitzung.socket` **mitten im Lauf** und startete damit den Agenten,
  während der Fortschrittsbalken die Leitungen 27/4 hielt (`[Errno 16]
  Leitung belegt`, Gesicht blind). Unter der Klammer startet der Socket jetzt
  nicht mehr im Modul, sondern am Ende (`klammer_aus`). Dazu rückt der
  Abschluss des Zeichners (`fortschritt_abschluss`: Ergebnisbild, LED-Zeichen,
  Anhalten) **vor** den Dienststart — erst zeichnen, dann die Anzeige
  freigeben, dann starten; dasselbe gilt für den Abbruchpfad. Tests
  `installer/tests/test-gateway.sh` (133, inkl. beider Richtungen),
  Gegenprobe 33/33 rot.
- **Ein gesetztes Gesicht war nur einen halben Sekundenblitz zu sehen**
  (15.11.2026, smilez: „wird das so schnell abgespielt … kaum zu sehen und
  sofort vorbei"): Nachgemessen statt geraten — die Bewegung der eingebauten
  Moods ist in Ordnung (0,5 s bis 21 s je Periode), zu kurz war die
  **Standzeit**: `set_face` setzte den Ausdruck, 0,45 s später blendete
  `arbeitet` ihn weg. Die Dauer entscheidet jetzt der Aufruf oder der
  Ausdruck (smilez: „bis Ablösung, oder x Sekunden/Minuten"): neues Feld
  `dauer_s` in der Mood-Definition (Vorgabe 0 = bis zur Ablösung; `BONG` und
  `JOINT` tragen 13 s = ein Zug), neuer Parameter `dauer` am Werkzeug
  `set_face` (0/leer = bis zur Ablösung, sonst Sekunden). Ohne Angabe bleibt
  der Ausdruck stehen, bis ihn jemand ablöst; mit Frist nimmt der Renderer
  ihn nach Ablauf zurück (`ablauf_pruefen`, je Bild, kein zweiter Faden) und
  das Gesicht kehrt zum vorherigen Ausdruck zurück. Ein Reflex (`verwirrt`,
  `fehler`) bricht jede Frist. Tests `tests/test_gesicht_haltezeit.py` (25),
  Gegenprobe 8/8 rot, `tests/test_ruhegesicht.py` und `test_mood_ablage.py`
  auf den neuen Vertrag umgestellt.
- **Ein Werkzeugaufruf im Fließtext wird ausgeführt, nicht nur gerügt**
  (15.11.2026, im Chatverlauf am Pi gefunden): Das Modell schrieb den Aufruf
  als JSON-Codeblock in die Antwort (`{"name": "set_face", "arguments":
  {"mood": "BONG"}}`) — das ist **kein** nativer `tool_calls`, wurde deshalb
  nicht ausgeführt und stand als Text in der Chatblase; die Antwort behauptete
  eine Ausführung, die es nicht gab. `agent/loop.py: textaufrufe()` erkennt
  jetzt beide Textformen (`TOOL: name {…}` und das JSON-Objekt im Codeblock),
  führt sie als **Rückfall** aus und nimmt das JSON aus der Antwort. Native
  Aufrufe bleiben der Standard; gerügt wird weiterhin einmal je Auftrag, damit
  das Modell zur Schnittstelle zurückfindet. Tests in `tests/test_agent.py`
  (179, drei neue Fälle).
- **Das Panel blieb nach einem Installerlauf dunkel** (15.11.2026, smilez:
  „das chimera Display ist aktuell dunkel"): Der Installer startet den Dienst
  in `98-service`, während sein Fortschrittsbalken das Panel noch hält — der
  Dienst bekam `[Errno 16] Leitung belegt auf /dev/gpiochip0: [27, 4]` und
  fiel dauerhaft auf `NullPanel`, obwohl der Zeichner zwei Sekunden später
  von selbst endete. Neu `NachholPanel` (`src/chimera/displays/nachhol.py`):
  Maße und Bildrate aus dem `Profil`, Bilder werden verworfen und nach einem
  Plan (2 s … 60 s) nachgeholt; beim Gelingen werden Licht, LED und das
  zuletzt verworfene Bild nachgezogen. Nur `OSError` wird nachgeholt — ein
  unbekannter Typ oder ein nicht ladendes Modul bleibt `NullPanel` mit Grund.
  `Panel.bereit` unterscheidet „kommt auf Glas" von „wird angenommen"; der
  Dienst fragt danach statt nach dem Klassennamen, und die Statuszeile zeigt
  „(blind)" samt Grund. Am Pi belegt: Dienst bei belegter Leitung gestartet →
  „wird nachgeholt", nach dem Freigeben „doch noch bekommen", Gesicht zeichnet.
  Tests `tests/test_nachhol_panel.py` (42 Punkte), Gegenprobe
  `tests/gegenprobe_nachhol_panel.py` 9/9 rot.
- **Ein Verlauf aus der Textzeit lehrte den verbotenen Weg** (15.11.2026, am
  Pi gefunden): Das Modell schrieb `TOOL: set_face {…}` als Text, obwohl die
  Werkzeugschnittstelle aktiv war und der Prompt sie verlangte — weil sein
  eigener Verlauf 26 solche Zeilen samt „Ergebnis von …" enthielt und die
  Rüge genau eine Runde half. Gegenprobe ohne Verlauf: dieselbe Frage direkt
  ans Gateway ergab einen nativen Aufruf (`tool_calls` mit `id`) — das Modell
  war in Ordnung, der Verlauf nicht. `ablage.abspielen()` entfernt Textaufrufe
  und ihre Ergebnisse jetzt aus dem **Fenster**; das Protokoll bleibt
  unangetastet (Regel 8d). Neu `tests/test_verlauf_saeubern.py` (6 ok).
- **Ein zweiter Textaufruf wurde als Antwort durchgereicht** (15.11.2026):
  Der Nutzer las „TOOL: set_face …" als Antwort, ohne dass etwas passierte.
  Jetzt fliegt der Aufruf aus dem Text; bleibt nichts übrig, sagt der Harness
  `NICHT_AUSGEFUEHRT` („es wurde nichts ausgeführt"). Mutation in
  `gegenprobe_werkzeug_weg.py` (jetzt 5/5 rot).
- **DeepSeek nahm keinen Verlauf mit Werkzeugaufrufen an** (15.11., am Pi
  gefunden): Die API antwortete auf jede weitere Runde mit **HTTP 422
  „missing field `tool_call_id`"** — der Chat war nach dem ersten
  Werkzeugaufruf dauerhaft blockiert (Journal: Retry alle 11 s). Ursache:
  Unser Verlauf ist neutral (Werkzeugname, kein Kennzeichen), die
  OpenAI-Form verlangt `tool_calls[].id` und `tool_call_id`. Neu:
  `verlauf_formen()` in `deepseek.rs` vergibt die Kennungen beim Senden
  (`call_1`, `call_2`, je Nachricht fortlaufend, über eine Warteschlange den
  Ergebnissen zugeordnet), macht aus `arguments` einen JSON-Text und lässt
  `tool_name` weg; eine vorhandene `id` bleibt. Tests: 4 neue in `deepseek`
  (cargo), Gegenprobe `gegenprobe-deepseek.sh` um **4 Mutationen** erweitert
  (jetzt 15, alle rot).
- **Der Chatverlauf war nach einem Neuladen weg** (Nutzerbefund 14.11.):
  `chat.js` holte beim Öffnen der Seite nur den Ereignisstrom — den Verlauf
  lud nur `sitzungWechseln()`, und das wurde für die Hauptsitzung nie
  aufgerufen. Jetzt lädt das Modul beim Öffnen die letzten 50 Einträge und
  **blättert beim Hochscrollen rückwärts** nach (Position bleibt stehen). Der
  Socket kennt dafür `vor` (Abstand vom Ende) und nennt `gesamt`; `max=0`
  wird auf 1 gehoben statt als leerer Verlauf auszusehen. Der erste
  Strom-Abruf nach dem Laden setzt nur die Marke, damit nichts doppelt
  erscheint. Tests: 11 neue in `tests/test_sitzung_socket.py` (Seiten,
  Grenzen, unsinnige Werte), Gegenprobe `vor wird ignoriert` rot; im Browser
  mit 240 Zeilen durchgespielt (50 → 100 → 240, `zeile-000` erreichbar).

- **Web-Passwort ließ sich nicht neu setzen.** Der Installer setzt den Hash
  nur einmal (aus `CHIMERA_WEB_PASSWORT`) und rührt ihn danach nicht an —
  nach einem vergessenen Passwort war die Oberfläche nicht mehr erreichbar.
  Neu: `installer/bin/web-passwort` (= `/opt/chimera/bin/web-passwort`),
  liest ohne Echo, schreibt atomar, startet das Gateway neu.
- **Die Erinnerung fragte die falsche Op** (13.11., am Gerät gefunden,
  behoben): Der Dienst schickte `freigaben_lesen`, das Gateway kennt nur
  `freigabe_lesen` — die Erinnerung hätte auf dem Pi **nie** geklingelt. Der
  Test war grün, weil die Gateway-Attrappe auf jeden Namen antwortete: ein
  Testdoppel, das nicht prüft, *was* gefragt wird, prüft nur sich selbst.
  Jetzt hält ein Test die Op aus `app.py` gegen den Verteiler in `dienst.rs`
  („Op muss im Gateway stehen"), dazu ein Fall mit namensgebundenem Gateway;
  Gegenprobe-Mutation `op-name-erfunden` (8/8 rot).
- **Eine Zeitgrenze hieß „nicht erreichbar"** (13.11.): Bricht das Gateway
  einen Chat nach 300 s ab (`ollama::AUFRUF`), meldete es
  „<host> antwortet nicht: …" — als wäre der Server weg. Bei einem Denkmodell
  ist er aber da und denkt noch; die Meldung schickt den Suchenden zum Netz
  statt zum Modell. Neu: `ollama::fehler_bei_aufruf` erkennt
  `ureq::Error::Timeout` und antwortet `zeitgrenze` mit Grenze und Verdacht im
  Text; alles andere bleibt `nicht_erreichbar`. Am Pi gemessen (13.11.):
  derselbe Chat, warmes `qwen3.6:27b`, **31 s** — die Grenze ist nicht knapp,
  aber sie ist endlich. Tests
  `ollama::tests::zeitgrenze_ist_nicht_nicht_erreichbar` und
  `…::andere_aufruffehler_bleiben_nicht_erreichbar`; Gegenprobe
  `rust/gegenprobe-denken.sh` um eine fünfte Mutation erweitert.
- **Ein Denkmodell, das nur denkt, meldete „leere Antwort"** (13.11.): Ollama
  liefert den Gedankengang getrennt vom Antworttext in `message.thinking`. Das
  Gateway las das Feld **nie** — kam weder Text noch Werkzeugaufruf, hieß es
  pauschal „Ollama lieferte eine leere Antwort", und der Suchende schaute am
  falschen Ende (Netz, Modell, Format). Jetzt ist das ein eigener Fehler
  **`nur_gedacht`** mit Länge und Auszug (`fehler.denkzeichen`,
  `fehler.denkauszug`, 400 Zeichen); der Gedankengang geht **nie** als Antwort
  durch. Belegt am 13.11. am Modellserver: ein Strom-Block mit 127 Zeichen
  `thinking` und danach die `tool_calls` — das Feld ist real. Derselbe Text im
  Python-Anbieter (`provider/ollama.py`), damit beide Wege dieselbe Auskunft
  geben. Tests `ollama::tests::nur_gedacht_ist_ein_eigener_fehler_kein_leerer_text`,
  `…::denkauszug_ist_begrenzt`, `…::denktext_neben_einem_aufruf_aendert_nichts`,
  vier Fälle in `tests/test_provider.py`; Gegenprobe `rust/gegenprobe-denken.sh`
  (vier Mutationen, alle rot).
- **Nach dem Selbstneustart blieben die Dienste aus** (13.11., vom neuen Test
  `test-klammer-lauf.sh` gefunden): Nachdem Schritt 00 `source/` erneuert und
  der Installer sich per `exec` neu gestartet hatte, rief der neue Prozess
  `klammer_an` **erneut** auf. Er traf alle Einheiten „inactive“, meldete „Es
  lief nichts“ und **leerte dabei die Merkerdatei** — am Ende stand „Start nach
  dem Lauf (vorher lief: )“ und nichts wurde gestartet. Jetzt hat die
  übernommene Klammer (`CHIMERA_KLAMMER=1`) **Vorrang**: Sie wird vor jedem
  neuen Anhalten geprüft. Der Fehler betraf jeden Lauf mit neuem Quellstand,
  also genau den üblichen Weg über einen Startbaum außerhalb von `source/`.
- **Werkzeuge fielen still durch, wenn ein Aufrufer die OpenAI-Form schickte**
  (13.11., am laufenden Gateway gefunden): `werkzeuge_nach_ollama` nahm nur die
  eigene Form `{name, description, parameters}` und warf alles andere **ohne
  Fehler** weg — das Modell bekam keine Werkzeuge, antwortete mit Text, und der
  Aufrufer hielt es für „das Modell kann keine Werkzeuge". Jetzt werden
  **beide** Formen angenommen (auch `{type:function, function:{…}}`), und ein
  Werkzeug-Satz, der komplett durchfällt, endet mit `werkzeuge_ungueltig`
  statt in einem stillen Verzicht. Belegt: mit der richtigen Form und
  `stream: true` kommt der Aufruf sauber zurück (`list_dir`,
  `{"pfad": "/tmp"}`) — Streaming ist also **nicht** die Ursache der
  Werkzeug-Misere. Tests `ollama::tests::werkzeuge_kommen_in_beiden_formen_an`
  und `…::werkzeuge_ohne_namen_sind_ein_fehler_kein_stiller_verzicht`;
  Gegenproben von Hand, beide rot.
- **Ein als root abgelegtes Passwort erreichte das Gateway nicht** (13.11., am
  Pi gefunden): `sudo chimera-gateway --geheim-ssh <host>` schrieb
  `config/geheim/ssh/<host>` als `root:root 0600`; das Gateway läuft als
  `chimera-gateway` und sah die Datei nicht — die Aufnahme antwortete
  „Für den Host liegt kein Passwort in der Ablage", obwohl das Ablegen
  „abgelegt" gemeldet hatte. Jetzt übernimmt die Datei den **Eigentümer ihres
  Ordners** (der gehört `chimera-gateway`), nicht den des Aufrufers. Test
  `geheim::tests::ein_als_root_abgelegtes_geheimnis_gehoert_dem_ordner`
  (überspringt sich in der Sandbox, weil PRoot `chown` nur vortäuscht — der
  Nachweis gehört aufs Gerät).
- **`force` war im Modul wählbar, aber nie erfüllbar** (13.11.): Die Stufe
  verlangt den Pfad des Zauns auf dem Ziel; ein Feld dafür gab es weder in
  der Tabelle noch im Modul — jede Aufnahme mit `force` endete in
  „force braucht einen Zaun-Pfad". Jetzt nimmt `ssh_host_setzen` das Feld
  `zaun` an (geprüft: absolut, ohne Leerraum, `"` und `,`) und **verlangt**
  es bei `force`; das Modul hat das Feld und schickt es bei der Bestätigung
  mit. Am laufenden Gateway belegt: die Zeile wird zu
  `restrict,command="/usr/local/bin/chimera-zaun" ssh-ed25519 …`.
  Test `ssh::tests::force_verlangt_einen_zaun_und_der_wird_abgelegt`,
  Gegenproben von Hand (Prüfung aus, Feld nicht abgelegt) — beide rot.
- **Die Oberfläche zeigt bei abgelaufener Sitzung wieder die Anmeldung**
  (13.11.): Ein Neustart des Gateways räumt die Sitzungen ab; jeder Klick
  danach kam als `401 nicht angemeldet` zurück, im Modul sah das aus wie
  „Modul nicht ladbar" oder wie ein Fehler der Aufnahme. Jetzt blendet der
  Rahmen bei `401` die Anmeldung ein, statt den Fehler in einem Modul zu
  zeigen. Gefunden beim Durchspielen von „Eintrag bestätigen" (`fee3d9c`).
- **Ein ersetztes Binary startet seinen Dienst neu** (13.11., am Pi
  gefunden): Der Installer legte das neue Programm ab, aber
  `systemctl enable --now` startet einen **laufenden** Dienst nicht neu. Auf
  dem Pi lief der Ausführer seit dem 12.11. 18:48 mit dem alten Binary
  (`/proc/<pid>/exe` stand auf `(deleted)`) und antwortete auf die neue
  Operation `ssh_aufnahme` mit „Unbekannte Operation" — der Test am Gerät
  schien zu beweisen, dass der Code fehlt. Jetzt: nach jedem Ablegen ein
  Neustart des zugehörigen Dienstes, und beim „schon vorhanden"-Weg ein
  Vergleich der **laufenden** Fassung (`/proc/<pid>/exe`) mit der Datei.
- **Das Gateway kommt jetzt an den Ausführer-Socket** (13.11.): `0610`-Rechte
  hin oder her — `sohelper.sock` gehört `chimera-sohelper:chimera` (0660),
  und `chimera-gateway` lief ohne Zusatzgruppen. Erster echter `op: ssh`-Aufruf
  am Gerät endete mit „Permission denied". Die Unit hat jetzt
  `SupplementaryGroups=chimera` — dieselbe Gruppe, über die der Ausführer
  den Gateway-Socket erreicht, nur in die andere Richtung.
- **Die Freigabe ließ sich am Gerät nicht speichern** (gefunden 12.11. beim
  Einspielen, Pi): `freigaben::datei` zeigte auf `config/freigaben.json`, die
  Gateway-Unit erlaubt dem Prozess aber nur die Ablagen aus Regel 5t —
  `config/` ist bloß Durchgang (751). Jedes Speichern endete mit
  `nicht_gespeichert: /opt/chimera/config/.freigaben.json.…neu nicht
  schreibbar: Read-only file system (os error 30)`, und Telegram `/frei` wie
  das Web-Modul waren damit Anzeigen ohne Wirkung. Der atomare Schreibweg
  braucht **den Ordner**, nicht die Datei, deshalb jetzt eine eigene Ablage
  `config/freigaben/freigaben.json` (700 `chimera-gateway`, wie `config/wahl/`);
  `gateway_ablagen` und `ReadWritePaths` nennen sie zusätzlich zu
  `state/log` (Protokoll der Freigaben, fehlte am Gerät ebenfalls). Regel 5t
  führt seither **fünf** Ablagen. Kein Umzug nötig: der alte Pfad war nie
  schreibbar, es liegt auf keinem Gerät eine Datei. Neuer Wächter
  `tests/test_ablagen_wirksam.py` (jeder Ordner, den der Gateway-Code unter
  `config/`/`state/` anspricht, muss in `ReadWritePaths` stehen;
  Gegenprobe `tests/gegenprobe_ablagen_wirksam.py` 4/4 rot), neue Mutation
  `M12b` in `counter-check-gateway.sh`. Dazu protokolliert ein
  Schreibfehler im Freigabe-Protokoll nicht mehr still, sondern landet im
  Dienstprotokoll (DESIGN sagt das zu, der Code tat es nicht).
- **Das Fortschrittsgesicht des Installers war nie zu sehen** (am Gerät
  gefunden, 12.11.): `_einstellung()` in `display/panel.py` baute den Pfad als
  `Path(os.environ.get("CHIMERA_ROOT", "")) / "opt/chimera/state/anzeige"` —
  ohne `CHIMERA_ROOT` ist das ein **relativer** Pfad, also abhängig vom
  Arbeitsverzeichnis. Der Zeichner des Installers startet aus seinem
  Verzeichnis, fand `state/anzeige` nicht und zeichnete in ein `NullPanel`:
  Balken „lief" (Spur: `gezeichnet 0.0 … 1.0`, PID lebte) und war trotzdem
  unsichtbar. Drei Änderungen:
  1. `_einstellung()` nimmt `/` als Wurzel, wenn `CHIMERA_ROOT` nicht gesetzt
     ist, und nennt den Pfad im Grund („…nicht lesbar", „…ist leer").
  2. `installer/lib/fortschritt.sh` gibt `CHIMERA_ANZEIGE` ausdrücklich mit
     (aus der Umgebung, sonst aus `state/anzeige`) — der Installer läuft damit
     auch dann richtig, wenn eine ältere `panel.py` auf dem Gerät liegt.
  3. Der Zeichner schreibt „KEIN Panel" in die Spur und auf stderr, wenn er
     blind zeichnet; der Installer warnt danach statt zu schweigen.
  Test: `_einstellung()` aus einem fremden Arbeitsverzeichnis (ohne
  `CHIMERA_ROOT` → `/`, mit `CHIMERA_ROOT` → Wurzel).
- **Auf einer frischen Installation wartet der Zeichner auf die Anzeige**
  (`fortschritt.py`, `_warte_auf_panel`; smilez 12.11.): Treiber und Erkennung
  kommen erst im Anzeigeschritt, vorher gibt es kein Panel. Statt blind zu
  zeichnen, fragt er alle 2 Sekunden erneut und beginnt, sobald
  `state/anzeige` geschrieben ist; ohne Anzeige bis zum Laufende sagt er es
  (Spur und stderr) und der Installer warnt. Beim **Update** steht die
  Einstellung sofort da — dann wird nicht gewartet. 5 Tests.
- **CI rot nach den nativen Werkzeugaufrufen** (`tests/test_gesicht_zustand.py`):
  Die Attrappe der Registry nahm kein `**kw` an, und ihr Antwort-Objekt hatte
  kein `werkzeuge` — beides ist jetzt Teil des Vertrags (ein Anbieter, der
  Werkzeuge trägt, muss beides können). Der Loop liest das Feld zusätzlich
  mit `getattr`, damit ein fremdes Antwort-Objekt ihn nicht mit `TypeError`
  aus dem Lauf wirft. Lokal lief der Test grün, weil er die Attrappe nicht
  mit Werkzeugen aufrief — der CI-Lauf hat es gefunden.
- **Die Gegenprobe zu Modul 55 maß nichts mehr** (`counter-check-rust.sh`):
  Seit das Ablegen und Prüfen des Binaries in `installer/lib/binary.sh` liegt
  (`186a116`, `a8098b4`), zeigten 11 von 13 Mutationen auf Muster, die in
  `steps/55-rust.sh` nicht mehr stehen — sie meldeten „Mutation griff nicht"
  statt zu prüfen. Gemerkt hat es niemand, weil die CI die
  `counter-check-*.sh` nicht fährt. Jetzt: Schritt 55 lädt die Bibliothek über
  `CHIMERA_BINARY_LIB` (Vorgabe unverändert der eigene Pfad), die Gegenprobe
  hat ein Ziel `lib` und verfälscht die Bibliothek selbst. Alle 13 Mutationen
  werden rot, jede am erwarteten Prüfpunkt. Der Rückbau-Prüfpunkt hieß
  außerdem noch `$_pfad` statt `$_ziel`.
- **Die Wahl sah einen leeren Katalog, weil der Anbieter anders heißt**
  (`dienst.rs`, am Gerät gemessen 11.11.): Die Netzsuche legt den Server als
  `ollama-192-168-178-100` an, der Dienst fragt `ollama` über die Adresse aus
  der `.env` — der Katalog lag unter der gefundenen Id, die Wahl unter
  `ollama` fand nichts und meldete `kein_modell`. `katalog_fuer` sucht jetzt
  zuerst unter der Id, dann unter **derselben Adresse**. Test mit beiden
  Namen (`der_katalog_der_netzsuche_gilt_auch_fuer_den_namen_ollama`).
- **Das Kontextfenster kam nie aus einer Messung** (`provider/gateway.py`):
  Der Dienst las den Katalog flach (`.get(modell)`), das Gateway legt ihn
  aber als `{"stand": …, "modelle": {…}}` ab (`daten::katalog_lesen`) —
  der Treffer war immer leer, und es blieb beim angenommenen Wert. Der Test
  hatte die falsche Form **nachgebaut** und war deshalb grün. Jetzt wird
  unter `modelle` gelesen, und der Test benutzt die echte Form.
- **`write_file` schrieb nicht sicher** (`agent/tools.py`): Die Nebendatei
  hatte einen festen Namen (zwei Schreiber teilten sie), es fehlte `fsync` vor
  dem Umbenennen (nach Stromausfall eine leere Datei), und bestehende Rechte
  gingen verloren (0640 wurde 0600). Jetzt: `mkstemp` vergibt den Namen je
  Schreiber, `flush` + `fsync` vor `os.replace`, `copymode` erhält die Rechte,
  und bei einem Fehler wird die Nebendatei weggeräumt. Test mit Gegenprobe
  (ohne `copymode` → rot).
- **Zwei Schreiber teilten sich dieselbe Nebendatei** (`daten.rs`,
  `.datei.neu` fest): Beim gleichzeitigen Zugriff über Gateway-Socket und
  `netzsuche`-Faden konnte das Umbenennen gelingen, während der Inhalt schon
  von der anderen Seite überschrieben war. Der Name enthält jetzt
  Prozesskennung und einen fortlaufenden Zähler (`sidecar_pfad`), das
  Vorab-Löschen entfällt damit. Test mit Gegenprobe (fester Name → rot).
- **`context_window` war geraten** (`provider/gateway.py` trug fest `32 000`):
  Das Gateway misst das Fenster längst (`/api/show` → `kontext` im Katalog),
  der Dienst konnte es aber nicht fragen — der Katalog war nur über die
  Weboberfläche erreichbar. Neu: `op: katalog_lesen` am Socket, und
  `GatewayOllama` holt das Fenster des bedienenden Modells daraus
  (`fenster_angenommen` bleibt `True`, solange es nur der Vorgabewert ist).
  Test mit Gegenprobe (Katalog nicht befragen → rot). **Das ausgelieferte
  Gateway-Binary kennt die Operation noch nicht** — bis zum Neubau antwortet
  es `op_unbekannt`, der Dienst bleibt beim Vorgabewert. Sicher, aber
  ungemessen.
- **Zwei Reparaturen konnten gleichzeitig laufen** (`--mojo --miracle`): Timer,
  `OnFailure=` und Installer hätten denselben Fehlversuch doppelt gezählt oder
  sich gegenseitig überschrieben (`mojo-versuche.json`). Ein reparierender Lauf
  nimmt jetzt eine **nicht blockierende** Sperre auf `state/mojo.lock`
  (`ReparaturSperre`); wer sie nicht bekommt, sagt es und endet mit 75
  (`EX_TEMPFAIL`). Test mit Gegenprobe (ohne Sperre → rot).
- **Der Oracle-Cache beantwortete eine größere Frage als gestellt**
  (`chimera-gateway --mojo --miracle --bereich netz`): Lag ein Ergebnis mit
  `exitcode 0` von vorhin da, endete der Lauf sofort mit 0 — ohne das Netz zu
  prüfen. Ist ein Bereich genannt, wird der Cache jetzt nicht befragt
  (`darf_cache_antworten`, DESIGN Regel „Mojo"); der Lauf prüft selbst, auf
  den gefilterten Bereich. Test mit Gegenprobe (Cache immer befragen → rot).
- **Die V1-Warnung hing am HAT-EEPROM, das unser Board nicht hat**: Die
  Meldung „Auf V1 führt die Button-Leitung 5 V — ein Tastendruck kann das
  Board stromlos schalten" erschien nur bei `present`, also auf unserem
  Gerät **nie** — genau dort, wo sie gebraucht wird. Sie hängt jetzt an
  `whisplay_in_betrieb()`: Soundkarte im Gerätebaum (das Overlay legt sie
  an, der eigene Treiber beweist das Board) oder EEPROM. Die Meldung „HAT
  nicht aufgesteckt oder ohne EEPROM" hieß es bei aufgestecktem HAT —
  jetzt „kein HAT-EEPROM (bei der WM8960-Fassung normal)". Am Pi gemessen:
  `sound/compatible` = `pisugar,whisplay-soundcard`, kein
  `/proc/device-tree/hat`. Test: 50 ok (sh, dash, BusyBox), Gegenprobe
  (nur EEPROM fragen) macht genau einen Fall rot.
- **Der Geheimnis-Prüfer hielt eine Anschrift aus dem Gateway-Binary für
  eine private Mailadresse.** Ein statisch gelinktes Programm bringt
  Zeichenketten fremder Bibliotheken mit (eine Anschrift eines
  OpenSSL-Mitwirkenden aus dem Krypto-Anteil); die Textsuche darauf
  blockierte den Push. Eine
  Binärdatei wird jetzt auch **am Inhalt** erkannt (NUL-Byte in den ersten
  2 KB), nicht nur an der Endung, und die übersprungenen Dateien werden
  benannt („1 Binaerdatei(en) uebersprungen") statt verschwiegen. Dieselbe
  Grenze wie die Endungsliste, die es schon gab.
- **`test-einstieg.sh` war in der CI unter BusyBox rot** (`c385136`). Der
  Test ersetzte `id` durch eine Attrappe im Suchpfad. Die BusyBox der CI
  (Ubuntu `busybox-static` 1.36.1) nimmt ihre eingebauten Befehle vor dem
  Suchpfad; `id -u` meldete dort 0, und der Test brach an seiner eigenen
  Schutzprüfung ab. Jetzt schützt eine `systemd-run`-Attrappe vor einem
  echten Lauf (in keiner Shell eingebaut), und die eine Prüfung, die einen
  gewöhnlichen Nutzer braucht, wird dort als übersprungen gemeldet, nicht
  als grün. Nachgestellt mit derselben BusyBox aus dem Ubuntu-Archiv.
- **Der Installerlauf hinterlässt sein Protokoll jetzt vollständig auf der
  Karte** — auch nach dem `exec`-Neustart in Modul 00 (Regel 10e). Ursache am
  Pi gemessen: `HELFER_UMGEBUNG` reichte `CHIMERA_LOG_DIR` an den Helfer
  weiter, aber nicht `CHIMERA_LOG_ZIEL`. In `lib/common.sh` gilt „`LOG_DIR`
  ist gesetzt" als `--log-dir` des Nutzers — dann wird das Ziel gleich der
  Quelle gesetzt, die Protokolle bleiben in `/run` (tmpfs), und `log_sync`
  gleicht absichtlich nichts ab. Belegt an `install-20261105-005936.log`:
  `/run` 10.719 B, `/opt` 1.902 B (bis Modul 00). Jetzt gehen beide Variablen
  durch die Umgebungsdatei; Nachweis nach dem Fix an
  `install-20261105-071018.log`: `cmp` identisch, 10.721 B auf beiden Seiten,
  13 Moduleinträge, „Fertig: 12 Module ohne Fehler", LED ok. Tests
  `test-helfer.sh` 51 ok, zwei neue Prüfungen (Ziel erreicht den Helfer, Ziel
  bleibt vom Quellordner verschieden); Gegenprobe: `CHIMERA_LOG_ZIEL` aus der
  Liste entfernt → rot. Der erste Anlauf der Prüfung war grün *ohne* Wert in
  der Datei (die Testschale hielt die Variablen noch) — deshalb `unset` vor
  dem Lesen.
- **Das Changelog war zerlegt**: „Hinzugefügt" kam zweimal (nach
  „Entfernt"), und zwei Punkte standen ohne Überschrift direkt nach dem
  Vorspann — beim Lesen unsichtbar, beim Auswerten nicht. Wieder in die
  Reihenfolge gebracht, die Dublette zusammengeführt; nur verschoben,
  kein Text geändert (Mengen der Zeilen vorher/nachher verglichen).
- **Leerlauf-Last des Renderers.** Grund war nicht der Transport, sondern die
  Bildrate: In der Ruhe schwingt das Gesicht, dadurch änderte sich jeder
  Rahmen flächig (44–60 % der Pixel, gemessen über 20 Rahmen). Der Umbau auf
  geänderte Bereiche brachte deshalb nichts (35,5 % statt 28,4 %, mehr
  Schreibaufrufe als vorher). Mit der Ruhe-Bildrate fällt die Last auf 10,8 %.
- **Vier Installertests liefen im CI gar nicht** — sie meldeten Fehler, die
  keiner waren. `test-helfer.sh` definierte seine `systemd-run`-Attrappe als
  Shell-Funktion mit Bindestrich: in dash und BusyBox-ash ein Syntaxfehler,
  die Datei wurde dort nie ausgeführt (0 statt 49 Prüfungen). Die Attrappe
  ist jetzt ein Skript im PATH. `test-launcher-hardware.sh`,
  `test-launcher-rc3.sh` und `test-source.sh` fuhren einen echten Lauf und
  landeten damit in der Abkopplung nach systemd-run — im CI-Runner nicht
  vorhanden, also rc 2 vor dem ersten Modul. Sie setzen nun `CHIMERA_HELFER=1`
  (die Lage des Prozesses, der die Arbeit ausführt) und eine
  `systemctl`-Attrappe; geprüft wird, was sie prüfen wollen. Alle vier sind in
  dash und BusyBox-ash grün, die Gegenproben `counter-check-helfer` und
  `counter-check-source` werden weiterhin rot.
- **Die Hilfe von `python3 -m chimera.displays --help` sah unter Python 3.13
  anders aus.** Ab 3.13 entfernt der Interpreter die Einrückung aus
  `__doc__` (Docstrings werden dedentet); die Befehlsliste verlor ihre vier
  Leerzeichen und war damit für Werkzeuge, die sich daran orientieren, nicht
  mehr zu erkennen. Die Hilfe wird jetzt ausdrücklich eingerückt und ist in
  3.11 und 3.13 Zeichen für Zeichen gleich.
- **Schritt 40 machte aus einem laufenden Dienst einen Befund.** Die
  Anzeige-Erkennung kann nicht messen, solange der Dienst SPI hält, und
  meldete „Leitungen belegt" — Schritt 40 wertete das als „keine Anzeige
  gewählt" (rc 1, gelbe LED) und kam nie zur Ton-Einrichtung. Jetzt gilt der
  in `state/anzeige` festgehaltene Typ, wenn sein eigener Nachweis zutrifft
  (`display_typ_nachgewiesen`); ohne Nachweis bleibt es ein Befund. Am Pi
  belegt: rc 0 im selben Zustand, in dem der alte Code rc 1 lieferte.
- **`NoisyRenderer.run()` stürzte in der zweiten Zeile ab.** Es las
  `TARGET_FPS` und `FRAME_TIME` als Modulglobale; die gab es nie, nur als
  Attribute. Unentdeckt, weil die Tests `render()` und `show()` aufriefen,
  nie `run()`.
- **`run()` hätte auch ohne diesen Fehler kein Bild ausgegeben** — es rief
  `render()`, das ein Bild zurückgibt, ohne es an das Panel zu schicken.
  Zwei Fehler auf demselben Weg, beide hinter demselben nie betretenen
  Zweig.
- **Die Temperaturkopplung war dauerhaft wirkungslos, und zwar lautlos.**
  `read_temperature()` las eine Konstante, die es nicht gab; der
  `NameError` fiel in ein `except Exception` und wurde zu `45,0 °C`. Die
  Müdigkeit des Avatars bei Hitze hat nie funktioniert. Genau die
  Fehlerklasse aus Regel 8a, gefunden mit dem neuen Werkzeug.
- **`app.py` öffnete ein Panel und warf es weg.** Auf echter Hardware wäre
  der SPI-Bus belegt und unbenutzt gewesen, während sich der Renderer ein
  eigenes Platzhalter-Panel baute.
- **Ein Fehler beim Anzeigen des Zustands verschwand in einer
  Debug-Zeile.** `Chimera.face` war ein namenloses `object`, die Methode
  wurde vermutet.
- `Registry.load()` konnte die mitgelieferte Mood-Bibliothek nie lesen —
  zwei unabhängig entstandene Dateiformate. Der Test daneben las die Datei
  selbst und rief `add()` auf, umging also genau die Funktion, um die es
  ging.
- `Channel.trim()` überschritt die Obergrenze, die es zusagt, um die Länge
  seines eigenen Abbruchzeichens.
- **Start:** `chimera.service` hängt jetzt an seinem Sitzungs-Socket (`Requires=`, `After=`). Der Zustand „Dienst läuft ohne Sitzungs-Socket“ kann nicht mehr entstehen; ein Neustart bringt beide in der richtigen Reihenfolge hoch.
- **Installer:** Die Klammer nimmt den Zustand vor dem Anhalten auf und stoppt Dienste vor Sockets — ein Dienst, den ein Socket mitnimmt, verschwindet nicht mehr aus der Liste und wird wieder gestartet.
- **Installer:** Klammer und Protokoll überleben den Selbstneustart aus `source/`; der abgekoppelte Helfer bekommt wieder `--helfer` und schreibt „fertig“.
- **Installer:** `systemd-run` läuft mit `--no-block`; ein Lauf mit Befund gilt nicht mehr als Startfehler, und die Meldung eines gescheiterten Starts enthält den Grund.
- **Installer:** Schritte starten während der Klammer keine Dienste und führen den Dienstnachweis nicht mehr mitten im Lauf.
- **Anzeige:** Die Pause für die Anzeige-Schritte setzt ihren Wiedereinstiegspunkt selbst und zeichnet kein „fertig" mehr — der Balken springt nicht mehr auf 100 % und zurück.
- **Anzeige:** Der Zustand „spricht“ zeigte ein Gesicht mit Ohr, also „hört zu“; der Zustand „arbeitet“ verwies auf einen Ausdruck `FOCUS`, den es nie gab, und blieb darum unsichtbar (jetzt `WORK`).
- **Gateway:** Eine Adresse für einen Ollama-Anbieter muss mit `http://` oder `https://` beginnen; alles andere wird beim Speichern abgewiesen.
- **Gateway:** Die Kopfzeile der Oberfläche (mit „Abmelden“) ist vor der Anmeldung nicht mehr sichtbar.
- **Installer:** Ein Download von einer Adresse mit Port (Spiegel, Test) prüft jetzt diesen Port statt 80 oder 443.
- **Anzeige:** Die Statuszeile unter dem Gesicht wird wieder gezeichnet —
  sie war gebaut, aber nicht an den Renderer angeschlossen.
- **Anzeige:** Die Statuszeile ist sichtbar: Sie zeigt ohne Meldung den
  Namen des Ausdrucks, in lesbarer Schriftgröße, und nennt einen fehlenden
  Sprachanbieter.
- **Anzeige:** Ein Tastendruck lässt die LED deutlich weiß blinken statt
  sie nur kurz aufzuhellen.
- **Anzeige:** Backlight und LED belasten bei festem Pegel die CPU nicht
  mehr (vorher rund 7 % eines Kerns im Leerlauf).
- **Anzeige:** Der Installer holt den Whisplay-Paneltreiber und seine
  Python-Pakete selbst ins venv; der Dienst zeigt das Gesicht, statt ohne
  Anzeige zu laufen.
- **Installer:** Die Anzeige-Erkennung meldet I2C nicht mehr fälschlich als
  inaktiv, wenn nur der Userspace-Zugang `i2c-dev` fehlt.
- **Installer:** Die Netzprüfung vor `apt` erkennt den Paketspiegel wieder als
  erreichbar; vorher wartete der Lauf zehn Minuten und brach ab.
- **Installer:** Auf Debian ohne `python3-venv` erkennt Schritt 50 jetzt, dass
  das venv nicht anlegbar ist, und holt das Paket nach.
- **Installer:** Ein halb angelegtes venv ohne pip (Rest eines abgebrochenen
  Laufs) wird erkannt und neu angelegt.
- **Installer:** Modul 50 rechnete mit der Repo-Wurzel, wo
  `dirname($0)/..` (`installer/`) liegt — eine echte Installation
  waere an `requirements.txt fehlt` gescheitert. Der Testbaum trug die
  Struktur an der falschen Stelle, deshalb blieb es unentdeckt.
- **Tests:** Der Modul-50-Test baute die Quellkopie verschachtelt
  (`src/chimera/chimera`) — der echte Lauf brach mit rc 2 ab. Ebenso
  legte die Gegenprobe ihren Schritt ausserhalb des Baums ab und
  scheiterte am fehlenden `common.sh`, nicht an der Verdrahtung.
- **Tests:** Der Bashism-Detektor schlug bei POSIX-Zeichenklassen
  (`[[:space:]]`) an — Fehlalarm.
- **Installer:** Eine Datei mit Zeilenumbruch im Namen fiel still aus der
  Prüfsumme heraus; jetzt bricht die Prüfung benannt ab.

### Sicherheit
- **SSH auf das eigene Gerät ist gesperrt (SSRF / Loopback-Bypass)**
  (Security-Befund 15.11.2026): Wer die eigene Adresse eintrug und freigab,
  ließ den Agenten per SSH auf sich selbst zugreifen; die Shell des lokalen
  `sshd` erbt dessen Netzrecht und hebelt `IPAddressDeny=any` aus (Regel 5n).
  **Ein Prüfer, drei Ebenen:** `setzen`/`vorschlag` (nichts wird gespeichert),
  `scan` (Hostschlüssel holen) und `verbinden` — die letzte sieht die
  **aufgelösten IPs** und fängt damit auch `localhost` und DNS-Namen ab.
  Gesperrt: `0.0.0.0`/`::`, Loopback, Link-Local, Multicast/Broadcast und
  jede eigene Adresse (aus `/proc/net/fib_trie` + `/proc/net/if_inet6`,
  Rückfall UDP-Route-Sonde, 30 s zwischengespeichert). Neuer Fehlercode
  `eigene_adresse_gesperrt`. Test + Gegenprobe (4 Verfälschungen rot).
- **Tailnet-Adressen gelten als eigene Adressen** (13.11.): `100.64.0.0/10`
  ist CGNAT — dort liegen Tailscale-/Headscale-Adressen. `web_abruf` holt von
  dort nur noch mit ausdrücklichem Eintrag in der Positivliste, wie von jeder
  anderen eigenen Adresse. Vorher galt das Tailnet als „das Internet".

### Bekannte Einschränkungen
- **Die Modultexte sind noch deutsch** (16.11.): Die Hülle (Anmeldung,
  Abmelden, Warnstreifen) und die Reiterbeschriftung folgen der Sprachwahl
  Deutsch/Englisch, die Texte *in* den Modulen noch nicht. Bewusst so
  ausgeliefert statt einer halben Übersetzung, die es verschweigt — die
  Seite sagt es, der Rest steht in der ROADMAP.
- **Die CI veröffentlicht kein Prerelease mehr von selbst** (smilez,
  11.11.): Der Installer nimmt das Binary aus `gateway/`. Gebaut und
  geprüft wird bei jeder Änderung an `rust/` weiter; veröffentlicht nur
  noch auf Wunsch (`workflow_dispatch` mit `prerelease: true`), wenn eines
  zum Testen gebraucht wird.
- **`MemoryMax=` wirkt auf dem Pi nicht.** Der RPi-Kernel startet mit
  `cgroup_disable=memory`. Gemessen: 150 MB unter `MemoryMax=20M` liefen
  durch. Regel 10q setzt deshalb auf Selbstbegrenzung, die noch nicht
  gebaut ist (Roadmap Phase 6).
- **Keine Sprachein- oder -ausgabe.** Sprache, Wake-Word und
  Umgebungshören sind entworfen, aber nicht gebaut.
- **Die Abo-Marke wird nicht aufgefrischt.** Läuft sie ab, greift der
  Rückfall auf das nächste Ziel. Koordinator fehlt.
- **Werkzeugaufrufe werden aus dem Text gelesen** (`TOOL: name {...}`),
  nicht über die Werkzeug-Schnittstelle der Anbieter. Funktioniert mit
  jedem Modell, ist aber nicht die saubere Lösung.
- **`Action.OFFLOAD` wird erkannt, aber nicht ausgeführt** — verdichtet
  wird erst an der nächsten Schwelle.
- **Nur ein Panel ist gebaut** (Whisplay). E-Paper und ST7789 sind
  entworfen (`docs/DISPLAYS.md`), nicht umgesetzt.
- **Die Statuszeile überträgt immer das ganze Bild.** Der Schalter
  `nur_zeile` ist vorgesehen, hat aber keine Wirkung — `panel.py` kennt
  keine Teilübertragung. Wer nur die unteren 40 von 280 Zeilen schickt,
  spart am teuersten Posten: SPI kostet 28,1 von 39,3 ms je Bild.
- **Die Statuszeile kennt keine gesichtsabhängigen Einstellungen.** Der
  Platz dafür ist vorgesehen (die Vorlage hat `[text_overlay]` je
  Charakter), bleibt aber leer, solange es keine Gesichter als Pakete
  gibt.
- **Die Statuszeile nutzt die Standardschrift von Pillow.** Sie ist klein
  und nicht auf 240 Pixel Breite abgestimmt; eine eigene Schrift ist
  nicht ausgesucht.
- **Die Temperaturkopplung ist nicht gebaut.** Der Verwalter könnte sie
  tragen (Quelle `hitze` mit Erneuerungsbedingung ist vorhanden), aber
  niemand misst die Temperatur und niemand degradiert die Anzeige.
  Befund B6 bleibt damit offen.
- **Auf der Zielhardware gemessen wurde bisher nur die Bildrate**
  (39,3 ms je Bild, SPI 28,1 davon) sowie Display, Ton, Mikrofon und LED.
  Statuszeile und Verwalter liefen dort noch nicht.
- **Nichts davon lief auf der Zielhardware.** Insbesondere ist die
  Bildrate von 15 auf einem Pi Zero 2 W nicht gemessen, sondern von Noisy
  übernommen.
- Der Renderer läuft als Faden im Hauptprozess (Regel 7a). Dass die
  globale Sperre dabei nicht stört, ist begründet, aber auf dem Zero 2 W
  nicht gemessen.

### Geprüft
- **Chatfenster, Einstellungen und Audio am Pi nachgemessen** (16.11.,
  chimera-pi, Stand `20a23a4`): `audio_lesen` meldet im Aus **80 %/80 %**
  (vorher „nicht messbar“ — `_amixer` verwarf den `stdout`, dann schwieg
  `amixer -q … sget`); an/aus schaltet 80 % und zurück. `avatar_lesen` →
  Kontrast 45, Helligkeit 255/80, Nachtfenster aus; `helligkeit_jetzt=150`
  antwortet „gilt bis 06:00“ und `get_display` liefert 150 als Tageswert,
  `zurueck` wieder 255; `helligkeit_tag=999` wird abgelehnt, ohne etwas zu
  ändern. Im Browser (Prüf-Gateway am echten Sitzungs-Socket): Reiter
  „Einstellungen“ rendert, die eigene Chatblase steht 400 ms nach dem
  Senden und wird nicht doppelt, Systemtext ist aus und lässt sich
  einblenden. Dienste danach `active`.
- **Die Restzeit-Anzeige der Freigaben hat jetzt einen Autotest** (13.11.):
  Bisher war das JS nur von Hand im Browser geprüft (ROADMAP). Neu:
  `tests/js/freigaben_restzeit.mjs` lädt die **echte** `freigaben.js` in Node
  (minimaler DOM-Ersatz, kein nachgebautes Modul) und prüft 23 Punkte — die
  Rechnung `dauerText` über alle Grenzen (unbefristet, abgelaufen, Sekunden
  unter 90, Minuten bis 1,5 h, Stunden bis 2 Tage, Tage) **und** dass die Karte
  den Text wirklich anzeigt. Rahmen `tests/test_freigaben_restzeit.py` (ohne
  `node` übersprungen, nicht still grün), Gegenprobe
  `tests/gegenprobe_freigaben_restzeit.py` mit vier Verfälschungen (Schwelle
  verschoben, Ablauf ignoriert, unbefristet als abgelaufen, Restzeit nicht
  angezeigt) — alle rot an der erwarteten Stelle. Dabei festgehalten: Eine
  abgelaufene Freigabe zeigt wieder „fragt einzeln“ und sagt **nicht**, dass
  sie abgelaufen ist (offene Entscheidung, ROADMAP).
- **Tailnet auf dem Pi: eingerichtet, gelesen und geschaltet** (13.11.,
  chimera-pi, Stand `00ca63e`): `tailscaled` 1.104.7 aus dem Tailscale-Repo
  installiert, Anmeldung am Headscale mit einem Preauth-Key über stdin (nie in
  der Prozessliste, danach gelöscht). Der Pi ist **`chimera-pi` = 100.64.0.5**.
  Gemessen am laufenden Gateway: `{"op":"tailscale"}` → `Running`, 4 Peers,
  1 online; mit befristeter Freigabe `{"op":"tailscale_steuern","aktion":"aus"}`
  → „Tailnet ausgeschaltet", Zustand danach `Stopped`; `"an"` → wieder
  `Running`. Freigabe danach zurückgenommen: derselbe Aufruf antwortet
  `tailscale_gesperrt`. Alle drei Dienste danach aktiv.
- **Die Fernausführung am Gerät geprüft — die vier Zusagen der Phase**
  (13.11., chimera-pi, Stand `585bb03`): zwei temporäre Nutzer `probe1`/
  `probe2` auf dem Gerät, zwei Hosts `p1`/`p2` auf `127.0.0.1:22`, beide über
  die normale Aufnahme angelegt und bestätigt. Dann:
  1. **Das freigegebene Ziel antwortet, ein anderes nicht.** Freigabe `ssh`
     nur für `probe1@p1`: `{"op":"ssh","host":"p1","befehl":"id -un"}` →
     `exitcode 0`, Text `probe1`; `host:"p2"` → `ssh_gesperrt` mit Grund.
  2. **Ein Hostschlüssel-Wechsel bricht ab.** Der eingetragene Hostschlüssel
     von `p1` gegen einen fremden (gültigen) ed25519 ausgetauscht → `ssh`
     endet mit `exitcode 255` und
     „WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED"; der alte Schlüssel
     zurückgeschrieben → wieder `brauchbar: true`.
  3. **`-D`/`-L`/`-R` sind nicht ausdrückbar.** `befehl:"-L 8080:127.0.0.1:22"`
     bzw. `"-o ProxyCommand=…"` erreichen das Ziel als **Befehl** (die
     Ziel-Shell antwortet „bash: -L: Ungültige Option"), und auf dem Gerät
     entsteht kein Listener (port 8080 gehört `chimera-gateway`, der
     Web-Oberfläche). Ein leerer `befehl` wird mit `befehl_fehlt` abgelehnt.
  4. **Dabei gefunden:** `sudo chimera-gateway --geheim-ssh` legte das Passwort
     als `root:root` ab, das Gateway sah es nicht (siehe „Behoben", `0def7e6`)
     — behoben und am Gerät nachgemessen: die Datei gehört danach
     `chimera-gateway`, die Aufnahme liest sie.
  Aufgeräumt: Freigabe zurück auf die leere Positivliste, beide Hosts
  gelöscht, Schlüssel gelöscht, Nutzer `probe1`/`probe2` entfernt
  (`userdel -r`), Hilfsskripte weg. Dienste aktiv, `/tmp` 1,4 MB.
- **Der Ausführer kommt nicht ins Netz — gemessen in seinem eigenen Prozess**
  (13.11., chimera-pi, Stand `cebd9da`): `IPAddressDeny` war bisher nur an der
  Unit und an einem fremden Prozess im selben cgroup gemessen. Jetzt lief die
  Probe **durch den Ausführer selbst**: eine Zeitfreigabe für `run_command`
  mit der Positivliste `["python3"]` (10 min, danach zurückgenommen), dann
  `{"op":"run","command":"python3 probe/netzprobe.py 1.1.1.1 443"}` über
  `/run/chimera/sohelper.sock`. Antwort:
  `ABGELEHNT 1.1.1.1:443 -> TimeoutError: timed out`, ebenso gegen
  `127.0.0.1:22`. Gegenproben: derselbe Aufruf **außerhalb** der Unit
  (`VERBUNDEN` auf beide Ziele), und ein root-Prozess, per `cgroup.procs` in
  das cgroup der Unit geschoben, bekommt ebenfalls `timed out` — der Riegel
  ist also das cgroup bzw. die Unit, nicht der Nutzer. Der Ausführer kann
  Netzzugang ausschließlich über einen von außen gereichten Deskriptor
  bekommen; `PrivateTmp=yes` trennt dabei auch `/tmp` (die Probe musste in
  den Arbeitsordner).
- **Am chimera-pi eingespielt (11.11.2026, Stand `a8098b4`):** Module 55 und
  99-sohelper grün, `tools/abgleich.sh` meldet „der eingespielte Stand
  entspricht der Quelle". Nachweise am laufenden System: Nutzer
  `chimera-sohelper` in **keiner** Gruppe, `/opt/chimera/sohelper` 700 und
  sein Eigentum, `/run/chimera/sohelper.sock` 0660 `chimera-sohelper:chimera`,
  Unit mit `IPAddressDeny=::/0 0.0.0.0/0`, `InaccessiblePaths=/opt/chimera/config`,
  `ProtectSystem=strict`, `ReadWritePaths=/opt/chimera/sohelper`,
  `NoNewPrivileges=yes`, keine `SupplementaryGroups`. `--ping` antwortet.
  Die vier Werkzeuge als Nutzer `chimera` über den Socket: schreiben, lesen,
  auflisten, `ls -l` laufen; `../../etc/passwd`, `sudo id` und `curl` werden
  mit denselben Texten abgelehnt wie vorher. **Ruhezustand: 492 kB RSS**
  (Gateway zum Vergleich 1592 kB, `MemoryCurrent` ist wie erwartet nicht
  gesetzt — Controller auf dem Pi aus).

- **Netzsperre ohne localhost-Freigabe am chimera-pi (10.11.):** Ein Prozess
  unter dem Nutzer `chimera` mit `IPAddressDeny=any` erreicht das Gateway
  über den Unix-Socket (`status`, Modell-Liste des Ollama-Servers im LAN);
  `127.0.0.1:8080` und das Internet sind zu. `IPAddressAllow=localhost`
  wird nicht gebraucht.
- **Hardware-Checkliste am chimera-pi (6.11.):** Kernel
  `6.18.59+rpt-rpi-v8` mit vorhandenem `/lib/modules/.../build`,
  `snd-soc-wm8960` und `snd_soc_whisplay_soundcard` geladen, ALSA-Karte
  „Whisplay Sound" mit Playback und Capture, Aufnahme (2 s, 16 kHz) mit
  Pegel max 1432 / rms 333 — also echtes Signal, keine Stille — und
  Wiedergabe mit Exitcode 0; unter Last 185 MB von 462 MB verfügbar.
  Offen bleibt die Whisplay-Revision (V2?): Das Board hat kein HAT-EEPROM,
  sie ist nur physisch zu lesen. Alles in `docs/HARDWARE.md`,
  Abschnitt „Ergebnisse am chimera-pi".
- **Ein Faden für die drei LED-Kanäle: gebaut, gemessen, verworfen**
  (3.11., Pi Zero 2 W). Die gemeinsame Kantenplanung spart 18 % der
  LED-Taktlast, wenn alle Kanäle denselben Tastgrad haben (Weiß), kostet
  aber 20 % mehr, sobald sie verschieden sind — also bei jeder Farbe, dem
  Normalfall beim Glow. Aufbau, Zahlen und die Lehre daraus stehen in
  `docs/research/LED-TAKT.md`; nachmessen mit `tools/pwm-vergleich.py`.
  Die drei Einzelfäden bleiben, der ROADMAP-Punkt ist damit zu.
- **Neustart mit Fortsetzung am Gerät belegt** (3.11., 21:40, Pi Zero 2 W,
  Kernel 6.18.50): Installer aus `81c047b` schreibt und aktiviert
  `chimera-mojo-fortsetzung.service` (Manifest-Eintrag `dienst`); Marker
  geschrieben, `systemctl reboot` → die Fortsetzung lief nach dem Start,
  meldete „der Neustart hat gewirkt … Marker entfernt" und entfernte den
  Marker. Ohne Marker meldet systemd „skipped, unmet condition check" mit
  `Result=success` — beim nächsten Boot also kein Befund. Alle fünf Units
  danach aktiv.
302 Tests, alle grün: 64 Agent, 68 Mood, 46 Installer, 41 Anbieter,
35 Skills und Gedächtnis, 21 Übergänge, 16 Renderer, 11 Anzeige. Jeder Regressionstest hat eine Gegenprobe. Die
Anbieterschicht und die Agent-Schleife wurden zusätzlich gegen einen
echten Ollama-Server geprüft.
431 Tests, alle grün: 361 Python, 70 Installer. Neu darunter 27 für die
Gesichtskette (`test_display_wiring.py`) und 24 für Regel 10k. Jeder
Regressionstest hat eine Gegenprobe, und die Gegenproben wurden gegen den
jeweils alten Code **verifiziert** — jeder der sechs Befunde färbt den
Test rot, wenn man ihn wiederherstellt.
Die Prüfung des H4-Stands gegen die Blaupause steht in
`docs/PRUEFUNG-H4.md`.
**Zum ersten Mal auf der Zielhardware gelaufen** (Pi Zero 2 W, DietPi
10.7, Kernel 6.18.50): Preflight mit Exitcode 0, Whisplay-Treiber gebaut,
ALSA-Karte `whisplaysound` registriert (Codec WM8960). Was sich dabei
gezeigt hat — auch die Fehlschläge und ihre Ursachen — steht in
`docs/HARDWARE-BEFUNDE.md`.
- **Bedarf am Pi gemessen** (3.11., Pi Zero 2 W, Kernel 6.18.50): RAM 462 MB
  gesamt / 359 MB verfügbar, Karte 117 GB mit 95 GB frei; `source/` 3 MB,
  `state/` 40 KB, `productive/` 107 MB; `chimera.service` 47 MB RSS,
  `chimera-gateway --dienst` 1,6 MB und 0,2 % eines Kerns; Mojo-Prüfung 528 ms bei
  6 MB Spitze. Die 100 MB vor einem Snapshot sind damit eine Untergrenze, kein
  gemessener Bedarf.
- **Ein voller Installerlauf endet grün.** Aus dem Klon auf Commit `e3cff04`
  (Doku, `rust/` unverändert): „12 Modul(e), ohne Fehler", `LED: ok (3 s)`,
  und `tools/abgleich.sh --erwartet e3cff04` bestätigt Quellbaum wie
  eingespielten Stand. Vorher endete jeder Lauf aus einem Zip mit einem
  Befund und gelber LED.
- **Das „Updated"-Gesicht wurde am Panel abgelesen** (2.11.): Gesicht,
  Fortschrittsbalken und „Updating…" stehen sichtbar auf der Anzeige und
  bleiben bis zum Dienststart stehen — nicht nur die Socket-Antwort stimmte.
