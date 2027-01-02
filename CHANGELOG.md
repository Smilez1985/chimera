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
- **Der Agent baut sein Gesicht selbst** (02.01.2027, Auftrag smilez 15.11.,
  DESIGN 3.3b „Nachtrag"). Beim Dienststart prüft
  `gesichtbau.braucht_bau`, ob `moods.json` fehlt oder leer ist; dann geht
  **ein** Auftrag ans Modell auf dem eigenen Kanal `gesicht` (höchstens fünf
  Ausdrücke, über `mood_anlegen` abgelegt; eigener Faden `gesichtbau` in
  `__main__.dienst`, `Chimera.gesicht_bauen`). Ein Fehlschlag wird beim
  nächsten Start erneut versucht — kein Merker nötig, die Ablage selbst ist
  die Bedingung. **Kern:** ein eigener Ausdruck, der wie ein Zustand heißt
  (`DENKT`), wird für diesen Zustand vor den eingebauten Kandidaten genommen
  (`Face._zustandskandidaten`, „Name = Zustand"; eingebaute Namen bleiben
  geschützt). Belege: `tests/test_gesicht_bau.py` 22 ok, Gegenprobe
  `tests/gegenprobe_gesicht_bau.py` 4/4 rot; bestehende Gesichtstests grün
  (test_gesicht_zustand 52, test_ruhegesicht 14, test_gesicht_haltezeit 48,
  test_gesicht_zustand_dauer 21, test_dienst 19).
- **Gemeinsamer ACP-Kern-Test über alle Transporte** (29.12.2026, DESIGN
  Regel „ACP“, Punkt 9). `rust/crates/gateway/tests/acp_transporte.rs` schickt
  **eine** Nachrichtenfolge (`initialize`, `session/new`, `session/prompt`,
  unbekannte Methode, kaputte Zeile, Prompt ohne Sitzung, Bildblock) an
  `chimera-gateway --acp-stdio` und an `--acp-socket PFAD` und verlangt
  dieselben Antworten (7 Antworten, 2 `session/update`-Meldungen) und dieselbe
  Erwartung; eine Hauptsitzungs-Attrappe am `sitzung.sock` fährt den Weg bis
  `TorAgent`. Dazu `cancel_bekommt_ueber_keinen_transport_eine_antwort` und
  `kaputte_zeile_beendet_keinen_transport` (je Transport). Beim ersten Lauf
  fielen zwei Fehler auf, die in keiner der beiden Einzel-Testsuiten standen
  (siehe Behoben). Belege: 3 Tests grün; Gegenprobe
  `tests/gegenprobe_acp_transporte.py` 2/2 rot.
- **ACP-Socket als systemd-Einheit im Installer** (24.12.2026, Schritt 99):
  `chimera-acp.socket` (`/run/chimera/acp.sock`, 0660 `chimera-gateway:chimera`,
  `RemoveOnStop=yes`) und `chimera-acp.service` (`--acp-socket`, `.env` für
  `CHIMERA_ACP_ERLAUBT`, `RestartPreventExitStatus=1 2`). Erstlauf schaltet
  den Socket ein und vermerkt ihn im Manifest, im Rueckbau wird er mit
  abgeschaltet; Klammerlauf startet ihn nicht (kein Zug waehrend der
  Anzeige). Belege: `installer/tests/test-gateway.sh` (16 neue Pruefungen),
  Gegenprobe `counter-check-gateway.sh` (acp-offen, acp-ohne-flag,
  acp-ohne-requires).
- **ACP-Kern auch über einen Unix-Socket** (24.12.2026, `chimera-gateway
  --acp-socket [PFAD]`): jede Verbindung bekommt einen eigenen Kern/`TorAgent`
  über `bedienen_nebenlaeufig` — dieselbe Tür wie stdio, derselbe Riegel
  (`CHIMERA_ACP_ERLAUBT`, Regel 5j); ohne Positivliste bleibt sie zu und der
  Prozess beendet sich benannt. Der Socket entsteht selbst (0660, ersetzt
  einen alten, leistet keinen Dienst) oder kommt von systemd (`LISTEN_FDS`).
  Noch offen: die systemd-Socket-Einheit im Installer.
  Belege: `acp_tor::tests::socket_tuer_antwortet_auf_initialize`,
  `tests/acp_aufruf.rs` (zu/Riegel, offen/initialize), Gegenprobe
  `tests/gegenprobe_acp_socket.py` (Riegel ausgebaut → rot).
- **ACP-Tor mit Lesefaden — `session/cancel` und Warteschlange** (22.12.2026,
  Entscheidung smilez). Der ACP-Transport liest in einem eigenen Faden
  (`bedienen_nebenlaeufig` in `rust/crates/acp/src/transport.rs`), Züge laufen
  in einem Arbeitsfaden. Damit kommt `session/cancel` während eines laufenden
  Zuges an (neuer Abbruch-Griff `Agent::abbrecher` — ohne Sperre; `TorAgent`
  prüft das Flag in kurzen Lesefristen am Sitzungssocket und antwortet
  `stopReason: cancelled`), und ein zweiter `session/prompt` wird angenommen
  und eingereiht. Tests: 25 in `chimera-acp` (u. a. `cancel_kommt_waehrend_des_zuges_an`,
  `zweiter_prompt_wird_eingereiht`; Gegenprobe `ohne_lesefaden_kommt_cancel_nicht_an`),
  Gateway-Suite 664 grün.

- **Ein Dienst je Anzeigeart: `chimera-<typ>.service` + `state/hardware.json`**
  (21.12.2026, Roadmap Phase 3, DESIGN 6e-Ergänzung). Die Dienst-Unit ist
  jetzt ein systemd-Template (`chimera-<typ>.service` je Typ, `Environment=CHIMERA_ANZEIGE=<typ>`);
  der Boot-Abgleich (Schritt 40) hängt nach der Erkennung den Alias
  `chimera.service` auf die Instanz der erkannten Anzeige um
  (`chimera-whisplay.service`, `chimera-gamepi13.service`, für das E-Paper
  `chimera-epd2in13b.service` — Modell am nrojb-Pi gemessen: Waveshare
  2,13" 3-farbig `epd2in13b_V4`, 122×250). Nur diese Instanz ist enabled
  und wird geladen; die anderen existieren nur als Template-Instanzen.
  Alle Aufrufer, die `chimera.service` nennen (Sitzungs-Socket,
  Gateway-Neustart, Rückbau), treffen über den Alias die aktuelle Anzeige.
  `state/hardware.json` hält fest, was erkannt wurde (`erkannt`, `zeit`,
  `quelle`, `board`, `ups` — INA219 an 0x43 als „UPS HAT C", sonst „nicht
  erkannt"). `test-service.sh` 105 ok, Gegenprobe 16/16 rot.
- **Die Anzeige wird bei Hitze gedrosselt — drei Stufen, am Pi Zero 2 W
  gemessen** (21.12.2026, Roadmap Phase 3). Gemessen (vier Busy-Schleifen):
  Leerlauf 39,2 °C, 60 °C nach ~2,5 min, 68,8 °C nach ~4,7 min, Frequenz
  noch 1 GHz; Firmware `temp_limit=75`. Stufen (`temperatur_stufe`,
  `render/avatar.py`): `ok` (<60 °C) unverändert · `warn` (60–70 °C)
  Bildabstand ≥ 0,25 s (4 Bilder/s, `temperatur_bremse`) · `critical`
  (ab 70 °C) ≥ 1 s **und kein neues Gesicht** — `_show_intern` zeichnet nur
  die Statuszeile über die Kopie des letzten Gesichts, die Temperatur wird
  weiter gelesen. Still: der Agent erfährt nichts. `thermal_droopy`
  (Lider/Schweiß) bleibt. Belege: `tests/test_temperaturstufe.py` 23 ok,
  `tests/gegenprobe_temperaturstufe.py` **3/3 rot** (Stufe immer ok;
  keine Bremse; critical zeichnet doch); `test_render` 16, `test_bildrate`
  35, `test_statuszeile_inhalt` 33, `test_display_wiring` 34 ok.
- **Entscheidungsprotokoll nur bei Wechsel — `Gesicht: Entscheidung
  <zustand>|<mood>|<quelle>`** (21.12.2026, Noisy-Recon). `signatur()` und
  `Face._protokoll()` in `agent/face.py`: eine INFO-Zeile, nur wenn sich
  Zustand, Ausdruck oder Auslöser (`zustand`, `agent`, `filler`,
  `filler-ablauf`, `ablauf`) ändern — kein Takt, kein neuer Faden. Vorher
  stand nur `log.debug` (im Dienst aus; gemessen 21.12.: 0 face-Zeilen in
  24 h Journal, 1033 Journalzeilen in 1 h insgesamt). Belege:
  `tests/test_entscheidungsprotokoll.py` 17 ok (Signatur; Zeile je Wechsel;
  100 Takte ohne Wechsel = 0 neue Zeilen), `tests/gegenprobe_entscheidungs-
  protokoll.py` **2/2 rot** (Vergleich entfernt; Quelle fehlt in der Signatur).
- **Zustands-Frist: ein hängender Zustand fällt nach 10 Minuten auf `wartet`
  zurück** (21.12.2026, Auftrag smilez aus dem Noisy-Recon: „Ein hängender
  Zustand hat keine Frist"). `Agent._state` schreibt bei jedem
  Zustandswechsel `Agent._fortschritt` fort; `Chimera.zustand_takt` (derselbe
  30-s-Takt wie Hitze-/Speicherwacht in `__main__.py`) meldet `wartet` und
  protokolliert eine Warnung, wenn am Gesicht ein Zustand steht, die Schleife
  aber länger als `ZUSTAND_FRIST_S` = 600 s keinen Fortschritt gemeldet hat.
  Reine Stufe `zustand_stufe(zustand, letzter_fortschritt, jetzt)` (Uhr als
  Parameter). Belege: `tests/test_zustand_frist.py` 20 ok (Stufe, Takt mit
  Doppel, `_state` schreibt fort), `tests/gegenprobe_zustand_frist.py` **2/2
  rot** (Frist wirkt nie; Fortschritt bleibt stehen).
- **Werkzeugaufrufe im Web-Chat als eigene, ausklappbare Zeile** (21.12.2026,
  Auftrag smilez 15.11.). Zugeklappt `⚙ read_file` (bei mehreren `⚙ n
  Werkzeugaufrufe`), aufgeklappt je Aufruf Name, Kurzfassung des Ergebnisses,
  Dauer und ob er **nativ** (`tool_calls`) oder als **Rückfall** (Aufruf im
  Text) lief. Dazu misst der Loop an der Ausführungsstelle Dauer und Weg
  (`Step.dauer_ms`, `Step.weg`, 0/"" = nicht gemessen), `Session.ask` gibt
  `schritte` (nur `tool`-Schritte, vier Felder) im Ereignis `antwort` mit
  — nur wenn es welche gab, wie `gedacht` —, das Gateway reicht sie durch
  (`sitzung::Ereignis.schritte`, `ereignis_json`). Belege:
  `tests/test_chat_werkzeug.py` 21 ok, `tests/gegenprobe_chat_werkzeug.py`
  **2/2 rot** (Schritte leer, Turn ohne Schritte), `tests/test_agent.py`
  255 ok (Weg nativ, Dauer > 0), `tests/js/chat_eingabe.mjs` 100 ok
  (`werkzeugListe`, `dauerText`), `tests/gegenprobe_chat_eingabe.py` 8/8 rot,
  `cargo test -p chimera-gateway` 663 + 6 ok.
- **Eigene Slash-Befehle als Dateien: `<heim>/befehle/*.md`** (21.12.2026,
  Claude-Code/Codex-Muster). Dateiname = Befehlsname; oben optional ein
  Frontmatter (`description:` oder `beschreibung:`), darunter der Prompt-
  Text mit Platzhaltern `$ARGUMENTS` (alles nach dem Namen) und `$1`…`$9`
  (die einzelnen Wörter). `Session.befehle()` liest sie, `GET
  /api/chat/befehle` liefert die Liste, der Chat hängt sie an das
  `/-Menü` (mit Beschreibung) und schickt beim Absenden den gefüllten Text
  als Nachricht (`befehlFuellen`). Neue Datei = neuer Befehl, kein Neustart.
  Belege: `tests/test_chat_befehle.py` 8 ok,
  `tests/gegenprobe_chat_befehle.py` **2/2 rot** (Frontmatter ignoriert,
  alle Dateien statt `*.md`), `tests/js/chat_eingabe.mjs` 87 ok
  (`befehlFuellen`, eigener Befehl erkannt/gedeutet/gefiltert),
  `tests/gegenprobe_chat_eingabe.py` 6/6 rot.
- **`!`-Shell-Durchgriff in der Prompt-Eingabe** (21.12.2026,
  OpenCode-Muster): `!befehl` schickt den Befehl an `POST /api/chat/shell` →
  Op `shell` → `Session.shell` → Werkzeug **`run_command`** — dieselbe
  Prüfung (keine Pipes/Umlenkung) und derselbe Ausführer wie beim Agenten,
  keine eigene Shell. Die Ausgabe geht als Nachricht `[Shell] $ …` in den
  Verlauf (der Agent sieht sie im nächsten Turn), der Chat zeigt Befehl und
  Ausgabe sofort; ein leerer Befehl tut nichts und sagt es. Belege:
  `tests/test_chat_shell.py` 8 ok, `tests/gegenprobe_chat_shell.py` **2/2
  rot** (falsches Werkzeug, Ausgabe nicht im Verlauf),
  `tests/js/chat_eingabe.mjs` um `shellBefehl`-Prüfung ergänzt; `/hilfe`
  nennt jetzt auch `!befehl` und `@datei`.
- **`@`-Dateireferenz in der Prompt-Eingabe** (20.12.2026). Ein `@` am
  Wortanfang (bis zum Cursor) öffnet die Dateiliste des Dienstes
  (`GET /api/chat/dateien?q=…` → Op `dateien` → `Session.dateien`: Dateien
  unter dem Heim des Agenten, relativ, ohne Verstecktes, ohne
  `sitzungen-ablage`/`logs`). ↑/↓ wählt, Tab/Enter setzt `@pfad` ein; eine
  Mail-Adresse ist keine Referenz (`atWort`). Beim Senden liest
  `Session.dateien_lesen` die genannten Dateien (nur innerhalb des Heims;
  kein `..`, keine absoluten Pfade; gekürzt bei 40 000 Zeichen) und gibt
  sie als `Dateien=` an `Agent.run` — sie gehen als eigene Systemmeldung
  `[Datei @pfad]` in den Verlauf, der Text des Nutzers bleibt, wie er
  getippt wurde. Belege: `tests/test_chat_dateien.py` 18 ok,
  `tests/gegenprobe_chat_dateien.py` **3/3 rot**, `tests/js/chat_eingabe.mjs`
  76 ok (`atWort`-Fälle), `tests/gegenprobe_chat_eingabe.py` 5/5 rot.
- **`/verdichten` — die mechanische Verdichtung auf Zuruf** (20.12.2026).
  Bisher lief `Agent._compact` nur an der Kontextschwelle von selbst; jetzt
  löst der Slash-Befehl sie aus: Op `verdichte` am Sitzungssocket →
  `Session.verdichten_verlauf()` (mit Schloss) → `_compact()`, Antwort
  „Verlauf verdichtet: N → M Nachrichten (Bericht mit Verweis, ohne Modell)".
  Zu kurz heißt zu kurz: sind es ≤ 6 Nachrichten, meldet der Chat
  „Nichts zu verdichten". Belege: `tests/test_agent.py` 246 ok (neu:
  `verdichten_verlauf` kürzt 14 → …, Marke im Bericht), `tests/js/
  chat_eingabe.mjs` 70 ok (`/verdichten` erkannt und gefiltert).
- **Kontextfüllstand im Chat sichtbar, Zwangs-Verdichten bei vollem
  Fenster** (20.12.2026, smilez: *„es fehlt noch ein Indikator dafür … bei
  100 % soll das Verdichten auch automatisch vom Harness erzwungen werden"*).
  `GET /api/chat/kontext` → `Session.kontext()` liefert `{genutzt, fenster,
  prozent, verdichtet_bei…}`; das Chat-Modul zeigt in der Statuszeile einen
  Balken mit „Kontext 42 % (12,3k / 32k)" (gelb ab 75 %, rot ab 95 %). Gezählt
  wird jetzt das **ganze**, was gesendet würde: `Agent._belegte_tokens` =
  Verlauf + Systemtext + Werkzeugschemas (vorher nur der Verlauf — am 17.12.
  waren es 30.885 echte gegen 27.914 Verlauf-Token). Nach dem Verdichten
  wird nachgemessen; steht die Schätzung weiter über der Schwelle (Verlauf
  zu kurz, einzelne Nachricht größer als das Fenster), endet der Lauf mit
  „Mein Gedächtnis … ist voll (~X von Y Token)" und **ohne** Modellaufruf,
  statt in den Overflow zu laufen. Belege: `tests/test_agent.py` 243 ok,
  `tests/gegenprobe_kontextvoll.py` 3/3 rot, `tests/js/chat_eingabe.mjs` 68 ok,
  `tests/gegenprobe_chat_eingabe.py` 5/5 rot.
- **`/compact` — verlustfreie Textkompression des Verlaufs durch ein
  In-Context-Wörterbuch (LTSC)** (20.12.2026; Papier „Kontext aus
  Chathistorie" vom 14.11.2026, Stufe 1). Wiederkehrende lange Phrasen
  (Befehlsausgaben, Regeln, Pfade) werden durch Makros `[w1]`, `[w2]` …
  ersetzt; das Wörterbuch steht vorn im Systemtext, den das Modell im selben
  Fenster liest. `verlauf.jsonl` und `self.history` bleiben **unverändert** —
  ersetzt wird nur die Kopie, die ans Modell geht; `woerterbuch.aufloesen`
  macht die Ersetzung rückgängig (verlustfrei). Steht `[wN]` schon im Text,
  bleibt das Wörterbuch aus (keine mehrdeutige Rückübersetzung). Gebaut:
  `agent/woerterbuch.py`, `Agent.verdichten_jetzt`/`mit_woerterbuch`, Op
  `verdichten` am Sitzungssocket, `POST /api/chat/verdichten`, Befehl
  `/compact`. Gemessen an einem echten Verlauf (82 k Zeichen, 124
  Nachrichten): 64 Einträge, **24,1 % geschätzte Tokens** gespart
  (27.914 → 21.198, Schätzung 3 Zeichen/Token). Belege:
  `tests/test_woerterbuch.py` 16 ok, `tests/gegenprobe_woerterbuch.py` 4/4
  rot, `tests/test_agent.py` 238 ok, `tests/js/chat_eingabe.mjs` 62 ok.
- **Slash-Befehle in der Prompt-Eingabe: `/hilfe`, `/neu`, `/archiv`,
  `/suche <begriff>`** (20.12.2026, smilez: *„fehlt ein / Befehlsmenü … wie
  es andere Harnesses anbieten"*). `/` am Anfang der Zeile öffnet über dem
  Feld ein Menü; weiter tippen filtert, ↑/↓ wählt, Tab/Enter übernimmt,
  Esc schließt. `/hilfe` zeigt die Liste im Verlauf, `/neu` und `/archiv`
  fragen wie die Knöpfe nach (die Handlung entscheidet der Nutzer),
  `/suche x` schickt dem Agenten den Auftrag, `web_suche` zu benutzen und
  mit Quellen zu antworten. Belege: `tests/js/chat_eingabe.mjs` **60 ok**
  (16 neue Fälle an `befehlLesen`/`befehleFiltern`/`befehlDeuten`),
  `tests/gegenprobe_chat_eingabe.py` **4/4 rot** (Filter aus, `web_suche`
  nicht beauftragt → Test rot).
- **Auslagern bei `Action.OFFLOAD` — große Werkzeugergebnisse gehen in eine
  Datei statt still zu bleiben** (19.12.2026). Die Schwellen liefern bei
  64 K+ zuerst OFFLOAD (128 K: Rest 20 K), vor COMPACT — bis dahin wurde es
  **erkannt und nicht getan** (`_run` kannte nur COMPACT und EXHAUSTED).
  Jetzt wandern die größten `role: tool`-Meldungen (>400 Zeichen) nach
  `sitzungen/<id>/ausgelagert/` neben `verlauf.jsonl`; im Fenster bleibt
  `[Ausgelagert: N Zeichen, <pfad> — mit read_file lesen]`, bis der
  Verbrauch unter die Schwelle fällt. Gelöscht wird nichts, das Protokoll
  behält alles (8d). Ohne Ablage wird nichts erfunden (0, gesagt).
  Belege: `tests/test_agent.py` **231 ok** (8 neue Prüfungen),
  `tests/gegenprobe_auslagern.py` (`_offload` gibt 0 → rot an der
  erwarteten Stelle).
- **Der Denktext des Modells ist im Web-Chat ausklappbar** (12.12.2026,
  Bestellung smilez: *„optional sehen, was die KI denkt (ein/ausblendbar)"*).
  Ollama liefert ihn in `message.thinking`, DeepSeek als `reasoning_content` —
  bisher wurde er **weggeworfen** (Ollama: nur im Fehlerfall `nur_gedacht`
  benutzt). Jetzt: das Gateway gibt ihn als `gedacht` mit, das Ereignis trägt
  ihn (nur wenn vorhanden — der Strom bleibt schlank), und `chat.js` zeigt
  einen **zugeklappten** Block „Denken (n Zeichen)". Zugeklappt heißt aus —
  das ist die Vorgabe; wer ihn lesen will, klappt auf. Am Panel erscheint er
  nie.
  Belege: Rust `661 passed` (neu: `denktext_geht_mit_einer_antwort_mit`,
  `ohne_denktext_kein_feld`), JS `chat_denktext.mjs` **9 ok** (Block bei
  Denktext, keiner ohne, keiner bei leerem, auch bei Fehlerblasen), Rahmen
  `tests/test_chat_denktext_js.py`. Gegenproben von Hand: Weitergabe im
  Gateway entfernt → Rust-Test rot; Block im JS entfernt → JS-Test rot
  (Quellen per `cmp` zurückgelegt).
- **Die Selbstauskunft misst das laufende Gateway-Binary gegen die Ablage**
  (11.12.2026, Faden aus der Übergabe). Bisher nannte „Ausgelieferter Stand"
  nur VERSION und das Alter der Dokumente — genau der blinde Fleck vom
  05.12.2026: Code von heute, Binary von vorgestern, alle Dienste „active",
  `run_command` monatelang tot. Jetzt wird `sha256` des laufenden Binaries
  (`/opt/chimera/bin/chimera-gateway`, übersteuerbar mit `CHIMERA_BINAR`)
  gegen `gateway/chimera-gateway-aarch64.sha256` verglichen; bei gleicher
  Prüfsumme steht der Bau-Stand aus `.stand` dabei, bei Abweichung beide
  Prüfsummen. Beleg: `test_selbstbild` **39 ok** (vorher 32),
  `gegenprobe_selbstbild` **11/11 rot** — die vier neuen Mutanten einzeln
  gefahren und die Meldung gelesen („anderer Inhalt wird als Abweichung
  gemeldet", „der Bau-Stand …", „fehlendes Binary …").
- **Der Titel entsteht aus dem ersten Satz** (09.12.2026, smilez: *„Darf Agent
  selbst setzen wenn ich keinen Titel setze"*). Bisher blieb eine Sitzung ohne
  Nutzertitel für immer „ohne Titel (Datum)" — auch die beiden alten Chats im
  Archiv werden so angezeigt.
  Neu: `Ablage.titel_aus_text()` bildet beim **ersten Satz des Nutzers** einen
  Titel im Harness, ohne Modell (erster Satz bis `.`/`!`/`?`, höchstens 60
  Zeichen, an der Wortgrenze gekürzt). Ein gesetzter Titel bleibt unberührt —
  `titel_setzen` überschreibt nie.
  Belege: `tests/test_sitzungen_themen.py` **26 ok** (vier neue Zusagen: Titel
  entsteht, bleibt, ein gesetzter bleibt); Gegenprobe weiter **5/5 rot**.
- **Chat: Knöpfe für „neuer Chat" und „Archiv"** (09.12.2026, Fortsetzung von
  „Sitzungen sind Themen"). Zwei Knöpfe in der Werkzeugleiste des Chats: **„+ Chat"**
  (fragt nach einem Titel; leer heißt, der Agent setzt ihn aus dem ersten Satz) und
  **„Archiv"** (mit Rückfrage, weil es die Hauptsitzung beendet). Die Route
  `POST /api/chat/neu` nimmt den Titel, prüft die Länge (max. 80 Zeichen, sonst
  `400`) und reicht ihn als Op `neu` an die Sitzung; `POST /api/chat/archivieren`
  gibt die Op `archivieren` weiter. Beide antworten `409` mit dem Grund, wenn die
  Sitzung ablehnt, und `502`, wenn sie nicht erreichbar ist.
  Ein Fehler landet als Systemblase im Verlauf, nicht im Nichts (der erste Anlauf
  rief eine `this.hinweis()`, die es nicht gibt — bei einem Fehler wäre der Klick
  also stumm geblieben).
  Belege: `tests/js/chat_sitzungen.mjs` **10 ok** (Knöpfe vorhanden, Routen und
  Rumpf geprüft, Fehler wird gezeigt); `cargo test -p chimera-gateway web::`
  **97 ok**, darunter drei neue (Titel wird getrimmt durchgereicht, 81 Zeichen
  abgewiesen, `archivieren` als eigene Op).
- **Sitzungen sind Themen: neuer Chat, Archiv, Suche, Nachsehen**
  (09.12.2026, Auftrag smilez: *„einen neuen leeren Chat zu starten sowie einen
  Chat ins Archiv zu schieben, sowie das Archiv der Chats zu durchsuchen und auf
  einen der Chats zu verweisen … Das bläht den KV Cache auf."*).
  Neu in der Ablage: `meta.json` je Sitzung mit **Titel** (der Nutzer setzt ihn;
  setzt er keinen, darf der Agent einmal einen aus dem ersten Satz bilden — ein
  späterer Aufruf ändert nichts), `archivieren()` als eigene Handlung,
  `suchen(begriff)` und ein `_quelle`-Weg, der **drei** Orte kennt: die laufende
  Sitzung, das entpackte Archiv und die gepackte `.tgz`.
  Neue Werkzeuge: **`chat_suchen`** (Fundstellen mit Sitzungs-ID, Titel, Zeile
  und Ausschnitt — kein Verlauf) und **`chat_lesen`** (Wortlaut aus einer
  genannten Sitzung, dieselben harten Grenzen wie `nachlesen`, max. 60 Zeilen).
  Am Sitzungs-Socket: `neu` nimmt einen **Titel**, dazu `archivieren` und
  `suchen`; `Session.neu()` legt die neue Sitzung an, setzt den Titel, setzt den
  Zeiger um und schiebt die alte ins Archiv — in dieser Reihenfolge, damit ein
  Abbruch keine halbe Wahrheit hinterlässt.
  **Die Ablage bleibt jung** (smilez: *„Entpackt Historie von 10 Chats, ab da
  wird gepackt (.tgz)"*): die zehn jüngsten Archive liegen als Verzeichnis
  (`archiv/<id>/`) und sind ohne Auspacken durchsuchbar; ältere wandern nach
  `archiv/<id>.tgz` — gepackt, ausgepackt und verglichen, erst dann gelöscht.
  Drei Fehler dabei gefunden und behoben: `suchen` übersah die **vorige**
  Sitzung (sie liegt bis zum übernächsten Wechsel in `sitzungen/`), `_quelle`
  kannte das **entpackte** Archiv nicht (chat_lesen lief dort ins Leere), und
  `ARCHIV_ENTPACKT` stand als Modulkonstante, wurde aber als Attribut benutzt.
  Belege: `tests/test_sitzungen_themen.py` **18 ok**; Gegenprobe
  `tests/gegenprobe_sitzungen_themen.py` **5/5 rot**; `test_ablage` 49,
  `test_sitzung_socket` 46, `test_agent` 215 ok.
- **Änderungen an der Ablage werden im Betrieb bemerkt** (04.12.2026, am
  Gerät gefunden). `Avatar` hielt seine Werte im Speicher und las die Datei
  **nur beim Start**. Eine von Hand oder von einem zweiten Programm geänderte
  `einstellungen/avatar.json` blieb damit wirkungslos — am Pi gemessen:
  Datei zurückgeschrieben, `avatar_lesen` zeigte weiter die Testtabelle, und
  erst ein Neustart von `chimera.service` brachte den Dateistand zurück.
  Das ist die zweite Hälfte der alten „Grenze: nur über die Datei": sie war
  nicht nur syntaktisch versperrt (falscher Prüfer), sie hätte auch bei
  gültiger Syntax nichts bewirkt.
  Neu: `Avatar.nachladen_wenn_geaendert()` vergleicht `mtime_ns` und Größe
  mit dem Stand, den die Werte abbilden; `avatar_lesen` und `ambient_takt`
  rufen es auf. Nach **eigenem** Schreiben wird der Merker nachgezogen —
  sonst hielte die Ablage die eigene Schreibung für eine Fremdänderung.
  Belege: `test_einstellungen` 124 ok (8 neue: frisch geladen, nach eigenem
  Schreiben, Fremdänderung erkannt und sofort wirksam, zweiter Aufruf ohne
  Wirkung, kaputte Datei → Vorgabe mit Hinweis); Gegenprobe
  `gegenprobe_einstellungen.py` **9/9 rot**, davon zwei neue („Nachladen
  ignoriert Fremdänderung", „eigenes Schreiben gilt als Fremdänderung").
- **Die Anker der Gegenproben werden jetzt geprüft — automatisch**
  (04.12.2026). Eine Gegenprobe verfälscht eine Stelle im Quelltext und
  erwartet, dass ein Test rot wird. Findet sie die Stelle nicht mehr (Umbau,
  Umbenennung), läuft sie **ins Leere**. Heute waren es vier solche Fälle an
  einem Tag, alle zufällig gefunden.
  Neu: `tools/gegenproben_pruefen.py` liest alle 58 Python- und 16
  Shell-Gegenproben, zieht Name, Zieldatei und Anker heraus und prüft, ob der
  Anker im heutigen Quelltext **genau einmal** steht. `134 Anker geprüft`.
  `tests/test_gegenproben_anker.py` ist der Wächter in der CI: ein toter oder
  mehrdeutiger Anker macht ihn rot, und er verlangt eine Mindestzahl
  geprüfter Anker (ein leeres Ergebnis ist sonst dasselbe wie „alles gut").
  **Beim Bauen des Werkzeugs fiel auf, wie leicht ein Prüfer lügt:** der erste
  Anlauf meldete sechs tote Anker, davon fünf Fehlalarme — mehrzeilige
  Literale wurden mit Leerzeichen statt Zeilenumbruch zusammengesetzt, und
  Pfade wurden nur ab Repo-Wurzel aufgelöst (`chimera/...` liegt unter `src/`).
  Erst nach beiden Korrekturen blieb genau **ein** echter Befund übrig.
  Doku: Werkzeug-Kopf, Gegenprobe `tests/gegenprobe_gegenproben_anker.py`
  (4 Fälle: lebender, toter, mehrdeutiger Anker, fehlende Zieldatei — alle
  wie erwartet).
- **„Wer kommt wann" — die Zeittabelle hat einen Editor** (04.12.2026,
  Fortsetzung des ROADMAP-Punkts „Umgebungsparameter"). Ein **Stundenraster**
  im Reiter Einstellungen: 24 Zeilen, je Stunde ein Feld
  (`COFFEE 1, JOINT 0.5`; ohne Zahl gilt 1; leer heißt Ruhe). Gespeichert
  wird weiter die **Fensterliste** `[[von, bis, {Name: Gewicht}]]` — gleiche
  Nachbarstunden werden zusammengefasst, leere Stunden fallen weg. Das Raster
  beantwortet die Frage, die man sich stellt; die Fensterlogik muss niemand im
  Kopf haben. Die Umrechnung in beide Richtungen steht als reine Funktion an
  der Klasse (`stundenAusFenster`/`fensterAusStunden`/`stundenText`/
  `textStunden`), damit der Knoten-Test die **echte** Datei prüft.
  **Kein stiller Fehlschlag:** ein Name, den die Bibliothek nicht kennt, wird
  mit Stunde und Grund abgewiesen und die Zeile rot markiert (Namensliste aus
  `/api/anzeige/ausdruecke`, dafür das Recht `anzeige-lesen` im Manifest);
  „speichern" bei Fehlern schreibt **nichts**. Das Komma trennt Ausdrücke und
  ist kein Dezimalzeichen — `COFFEE 0,5` wird abgewiesen statt als
  `COFFEE 0` gelesen.
  Belege: `tests/js/einstellungen_seite.mjs` 36 ok (13 neue für Raster,
  Rundlauf, Text und Fehlerfälle); Gegenprobe
  `gegenprobe_einstellungen_seite.py` 6/6 rot, darunter „eine Stunde zu viel",
  „Rückweg fasst nicht zusammen", „Gewicht ignoriert", „unbekannter Ausdruck
  still angenommen". Das Raster wird nur beim Laden und nach dem Speichern
  gezeichnet — sonst löschte der nächste Reglerzug eine ungespeicherte Eingabe.
- **Die Zeittabelle ist einstellbar — damit ist der ROADMAP-Punkt
  „Umgebungsparameter" geschlossen** (03.12.2026). `FENSTER` (welcher Ausdruck
  zu welcher Stunde und mit welchem Gewicht) war eine Modulkonstante. Jetzt
  Feld `filler_fenster` in der Ablage; `Ambiente` hält die Tabelle als
  Instanzfeld, `kandidaten`/`gewicht` nehmen sie als Parameter, und eine
  ungültige Tabelle **ändert nichts** (Stunde 25, Gewicht 0 oder `von >= bis`
  werden mit Grund abgelehnt — sonst käme ein Ausdruck nie oder immer).
  Ohne eigene Angabe gilt die Konstante: **kein zweiter Ort für eine
  Vorgabe**. **Grenze (bis 04.12.2026):** als „nur über die Ablage (JSON)"
  benannt — auch das traf nicht zu, siehe „Behoben": der Ladepfad verwarf
  eine von Hand geschriebene Tabelle mit demselben falschen Prüfer. Seit
  04.12. im Reiter bedienbar, siehe „Wer kommt wann".
  Belege: test_ambiente 46 (mit Wirkungsprobe: Kaffee kommt nach eigener
  Tabelle auch um 3 Uhr), test_einstellungen 116.
- **Standzeit eines Fillers ohne eigene Länge ist einstellbar**
  (03.12.2026, Fortsetzung des ROADMAP-Punkts). `FILLER_SEKUNDEN` (20 s) stand
  als Konstante in `agent/face.py`; jetzt Feld `filler_sekunden` (1–120 s) in
  der Ablage mit Eingabe im Reiter. `Face` liest es aus einem Attribut, das der
  Dienst bei jedem Takt setzt — wirkt ohne Neustart. Untergrenze **1 s, nicht
  0**: ein Filler mit 0 s wäre keiner, er würde im nächsten Takt ersetzt und
  die Anzeige flackerte.
- **Sperre je Ausdruck ist einstellbar** (03.12.2026, ROADMAP-Punkt
  „Umgebungsparameter einstellbar" vom 16.11.). `SPERRE_JE_AUSDRUCK_S` stand
  als Konstante in `agent/ambiente.py` — derselbe Idle-Filler kam fruehestens
  nach 20 Minuten wieder, und der Nutzer konnte das nirgends aendern. Jetzt
  ist der Wert ein Feld der Ablage (`filler_sperre_minuten`, Vorgabe 20) mit
  Eingabe im Reiter Einstellungen; der Dienst liest ihn bei jedem Takt, eine
  Aenderung wirkt also ohne Neustart. Untergrenze 60 s: eine Sperre von 0
  hiesse, dass derselbe Ausdruck sofort wieder kommen darf — dann waere die
  Weiche sinnlos. `FENSTER` und `FILLER_SEKUNDEN` bleiben Konstanten.
  Belege: test_ambiente 38 (mit Wirkungsprobe: derselbe Filler kommt nicht
  zweimal hintereinander), test_einstellungen 107, avatar_seite 6;
  Gegenprobe gemessen (**Untergrenze entfernt → rot**).
- **ty 1.1.0 als Typenprüfung, mit Baseline und eigenem CI-Job**
  (03.12.2026, Auftrag smilez: „Installier dir ty v1.1.0 von Astral und nutze
  es aktiv"). `ty check src/chimera` findet im Altbestand **107 Befunde in 32
  Datei-Regel-Kombinationen** — überwiegend fehlende Annotationen (`object`
  statt echtem Typ), keine Bugs; die zwei `not-callable` mit `~None`
  (`session.py:178`, `:240`) prüfen `is None` vorher, ty verfolgt das
  Narrowing durch `self.` nur nicht. **Statt alles auf einmal** ist die
  Befundmenge in `tools/ty-befunde.txt` eingefroren: `tools/ty_baseline.py`
  meldet einen **neuen** Befund als Fehler (Rückgabe 1), einen
  verschwundenen als Hinweis. Der Schlüssel ist **Datei + Regel, nicht die
  Zeile** — Zeilennummern wandern bei der ersten Einfügung darüber, eine
  Baseline darauf wäre nach jedem Commit falsch. Fehlt `ty`, ist das Ergebnis
  „nicht prüfbar" (2), nicht „sauber". CI-Job `typen` holt die Fassung
  **fest 1.1.0** mit geprüfter Prüfsumme — nicht „latest", sonst wäre die
  Baseline ohne Codeänderung falsch.
  Belege: `tests/test_ty_baseline.py` 15 ok; Gegenprobe gemessen (neue
  Befunde ignoriert → 3 FAIL).
- **Zwei Befund-Pfade im Rückbau sind jetzt nachgestellt** (03.12.2026).
  `gateway_rueckbau` setzt `_gr_befund=1` an fünf Stellen; drei deckte
  `test-gateway.sh` ab, zwei nicht: „blieb stehen" (ein `rm -f` trägt nicht)
  und „Nutzer blieb" (ein `userdel` trägt nicht). Ein Zweig, den kein Test
  erreicht, ist nicht bewacht — die Meldung hätte fehlen können, ohne dass
  es auffällt. Erzwungen wird das über Attrappen (`HEMMUNG=rm|userdel`), weil
  ein echtes Scheitern in der Sandbox nicht herstellbar ist (als root geht
  `chattr +i` überall durch). Belege: `test-gateway.sh` 140 ok; Gegenprobe
  gemessen (**beide Meldungen ohne Befund → 2 FAIL**, sonst nichts).
- **Abgleich der Pausenzeiten zwischen Chimera und dem Wächter**
  (03.12.2026). Die Vereinbarung „01:45–11:00, Mo–Fr" steht an zwei Orten
  (Wächter auf den Handys, Chimera auf dem Pi) — bisher prüfte niemand, ob
  sie auseinanderlaufen; dann ruht DeepSeek zu anderen Zeiten, als der
  Wächter Pause macht. `tools/pausenabgleich.py` liest beide und nennt jede
  Abweichung mit beiden Werten. **Fehlt die Konfiguration, ist das Ergebnis
  „nicht prüfbar" (2), nicht „gleich"** — eine Auskunftslücke ist keine
  Übereinstimmung. Der Schalter an/aus wird nicht verglichen: er darf je
  Gerät verschieden sein. Am Gerät gemessen: heute gleich.
  Belege: `tests/test_pausenabgleich.py` 15 ok; Gegenprobe gemessen
  (**Vergleicher blind → 9 FAIL**).
- **Kostenpause: kostenpflichtige Anbieter ruhen im Nachtfenster**
  (03.12.2026, Auftrag smilez: „Chimera muss die Pause bei Verwendung von
  DeepSeek auch einhalten"). Die Sperre sitzt in `Registry.call`, **vor**
  dem ersten Versuch — nicht in der Oberfläche, weil eine Sperre dort eine
  Bitte wäre. Gesperrt wird nur `CostClass.METERED`; Ollama (`FREE`) läuft
  weiter. Fällt das letzte Ziel weg, kommt ein `NoProvider` mit Klartext
  (Fenster, Anbieter, wo man abschaltet) statt einer Warteschlange bis 11:00.
  Sie gilt **auch bei ausdrücklicher Modellwahl** — sonst wäre der
  Kostenschutz über die Wahl abschaltbar. Ablage `config/kostenpause.json`
  mit `aktiv` (Vorgabe **an**), `von`, `bis`, `tage`; fehlende oder kaputte
  Datei → Vorgabe **und** Hinweis, nie stilles „aus". Vorgabe 01:45–11:00,
  Mo–Fr wie der Wächter. `Reply.pausiert` sagt, ob deswegen ein anderes
  Modell geantwortet hat.
  **Bedienbar** ist sie im Reiter Einstellungen (eigene Karte: an/aus, von,
  bis) über `/api/einstellungen/kostenpause` — GET liest, POST schaltet; das
  Gateway prüft Recht und Methode, geschrieben wird beim Dienst. Ein
  ungültiger Wert wird mit Grund abgewiesen, nie still auf die Vorgabe
  gesetzt. Belege: `tests/js/einstellungen_seite.mjs` 17 ok (Gegenprobe:
  Schalter ignoriert → 4 FAIL), Rust `einstellungen_tuer` (Gegenprobe: GET
  verwehrt → rot).
  Belege: `tests/test_kostenpause.py` 45 ok,
  Gegenprobe gemessen (**Sperre ausgebaut → 3 FAIL**), Nachbarn grün
  (`test_provider` 44, `test_gateway_provider` 60).
- **ACP: der Zug-Weg über den vorhandenen Socket** (01.12.2026). Auf
  Entscheidung von smilez wird die ACP-Tür angebunden **wie die SSH- und die
  MCP-Tür**: ein blockierender Aufruf über den Sitzungs-Socket, Freigabe davor,
  kein eigener Dienst und kein zweiter Verlauf. Neu ist der Op `acp_prompt`
  im Sitzungs-Socket — er fährt den Turn über `Session.ask` und gibt dessen
  Text zurück (statt nur „ok"). `frage` bleibt unverändert, die Web-Oberfläche
  verlässt sich auf die sofortige Quittung. Beleg: `tests/test_acp_weg.py`
  (3 ok), Gegenprobe gemessen (ohne Text im Aufruf wird der Test rot).
- **ACP: der Agent fährt Züge** (01.12.2026). `TorAgent` verbindet sich mit
  `sitzung.sock` (wie SSH mit dem Ausführer, `CHIMERA_SITZUNG_SOCKET` für
  Tests), `session/new` vergibt einen Namen für die eine Hauptsitzung, und
  `session/prompt` antwortet mit `end_turn`, sobald der Turn durch ist. Eine
  fremde Sitzungs-ID wird abgelehnt; ohne erreichbare Sitzung nennt die Tür
  den Grund statt stumm zu bleiben. Belege: 3 Unit-Tests, 6 Integrationstests
  am gebauten Binary, Gesamtsuite 630 ok.
- **ACP: Fortschritt während des Turns** (01.12.2026). Der Sitzungs-Socket
  schickt während eines `acp_prompt` Zwischenzeilen (die Ereignisse der
  Sitzung) und am Ende die Antwort; die Tür reicht sie als `session/update`
  mit `agent_message_chunk` an den Editor weiter, bevor `end_turn` kommt.
  Der Turn selbst bleibt blockierend — der Editor sieht aber, dass etwas
  läuft. Beleg: Test mit echtem Unix-Socket in `acp_tor` (4 ok), Gegenprobe
  gemessen (Fortschritt nicht weitergereicht → rot).

- **Eigener CI-Job für die langsamen Gegenproben** (01.12.2026). Gemessen
  unter busybox, einzeln: `source` 491 s, `helfer` 369 s, `service` 701 s,
  `mojo` 447 s, `mikro` 541 s, `rust` 841 s — zusammen rund 57 Minuten. Sie
  laufen jetzt in `gegenproben-langsam` (Zeitbudget 100 Minuten, nur auf Push
  nach `entwicklung` und auf Anforderung), statt nie zu laufen. Die früheren
  Angaben „>400 s" waren Untergrenzen aus einem Lauf mit `timeout 400`.
  `counter-check-gateway` bleibt draußen: läuft auch in 1500 s nicht durch
  (rc 124) und steht als eigener Punkt in der ROADMAP.

- **Fünfzehn Installer-Gegenproben laufen jetzt in der CI** (01.12.2026).
  Bis dahin waren **zwei von 23** verdrahtet — die übrigen 21 nie. Eine
  gemessene Auswahl entscheidet, welche laufen: `installer/tests/gegenproben-ci.txt`
  nennt je Skript die **gemessene Laufzeit** und einen Zustand
  (`ci` / `langsam` / `offen`). Die Spanne ist der Grund für eine Liste und
  keine Regel: **5 s bis über 12 Minuten** (counter-check-tls 5 s,
  counter-check-rust >778 s).
  Gelaufen wird zusätzlich nur, was betroffen ist (dieselbe Auswahl wie bei den
  Python-Tests). Beleg: `installer/tests/test-gegenproben-liste.sh` (3 ok) —
  jede Gegenprobe steht genau einmal in der Liste, jede Zeile nennt Zeit und
  Zustand, und als `ci` ist nur gelistet, was unter 90 s bleibt.

- **Die ACP-Tür ist erreichbar — über stdio** (01.12.2026). `chimera-gateway
  --acp-stdio` spricht JSON-RPC 2.0 über Ein- und Ausgabe (der Standard-
  Transport von ACP) und hängt **am Riegel**: ohne `CHIMERA_ACP_ERLAUBT` öffnet
  sie nicht und endet mit Fehlerstatus.
  `initialize` antwortet mit den Fähigkeiten des Kerns; `session/new`,
  `session/prompt` und `session/cancel` antworten mit einem **benannten**
  Fehler (`-32000`, „noch nicht angebunden") — kein Schweigen, kein Absturz.
  Damit ist der Kern zum ersten Mal von außen benutzbar und am Gerät mit einer
  Pipe prüfbar:
  `printf '{"jsonrpc":"2.0","id":1,"method":"initialize"}\n' | chimera-gateway --acp-stdio`
  Belege: `tests/acp_aufruf.rs` **6 ok** (initialize antwortet, session/new
  benennt, ohne Liste verweigert). Gegenprobe gemessen (initialize leer →
  rot). Gesamtsuite **628 ok**.
  **Was noch fehlt:** Socket am Gateway, Anbindung des Agenten (Hauptsitzung),
  Vermittler für Editoren auf anderen Rechnern.

- **Der Riegel der ACP-Tür steht — und er ist messbar** (01.12.2026). Nach
  Architekturregel 5j startet eine Tür von außen **ohne Positivliste nicht**:
  kein Vorgabewert, kein „offen, wenn leer". Die Liste kommt aus der Umgebung
  (`CHIMERA_ACP_ERLAUBT`, kommagetrennt), nie aus dem Repo.
  `chimera-gateway --acp-tor` sagt, ob sie aufgehen darf — **ohne den Inhalt zu
  verraten**, nur die Zahl der Einträge. Die Tür selbst (Socket, Session-Anschluss)
  ist der nächste Schritt; der Riegel steht schon davor.
  Belege: `tests/acp_aufruf.rs` 4 ok (leer, nur Leerzeichen, nur Kommas → zu;
  zwei Einträge → offen, ohne Namen zu nennen). Gegenprobe gemessen
  (Prüfung entfernt → rot).

- **Der ACP-Kern liegt jetzt im Gateway** (01.12.2026). `rust/crates/acp` war
  gebaut — aber von **keinem Programm** eingebunden: `strings chimera-gateway |
  grep acp` ergab **0**. Von einer IDE war der Agent damit nicht erreichbar, und
  niemand hätte es gemerkt, weil alle Tests grün waren.
  Jetzt ist `chimera-acp` eine Abhängigkeit des Gateways, und `chimera-gateway
  --acp` gibt Protokollversion und Fähigkeiten aus. Die **Tür** (Socket,
  Anmeldung, Positivliste je DESIGN-Regel „ACP") ist der nächste Schritt; dieser
  hier ist der kleinste, der am Gerät prüfbar ist.
  Beleg: Integrationstest `tests/acp_aufruf.rs` startet das **gebaute Binary**
  und sieht hin. **Gegenprobe gemessen:** den Aufruf in `main` durch eine
  falsche Zeile ersetzt → Test rot. Ein Unit-Test auf `acp_auskunft()` allein
  blieb dabei grün — die Verdrahtung sah er nicht.

- **Anbieter-Adressen gehen durchs Urteil** (01.12.2026, DESIGN-Regel „Die
  Tore am Gateway"). Eine Adresse aus der Anbietertabelle ist ein **Eintrag
  des Nutzers**, kein Literal im Code — deshalb prüft `ziel::basis_pruefen()`
  Schema und Anmeldung, bevor gesprochen wird. Ein Eintrag ohne `http://`,
  mit fremdem Schema oder mit `user@host` in der Adresse wird als
  `adresse_ungueltig` benannt, statt später als „nicht erreichbar" aufzutauchen
  (die falsche Spur). Ein Anbieter im eigenen Netz bleibt erlaubt — Ollama im
  LAN ist genau dieser Fall, deshalb wird die aufgelöste Adresse hier **nicht**
  erzwungen.
  Belege: `cargo test chimera-gateway` 622 ok (2 neue in `basis_tests`,
  1 in `ziel::`), Gegenprobe gemessen (Prüfung entfernt → rot).

- **Stufe 4 im echten Pfad: die aufgelöste Adresse wird vor dem Verbinden
  beurteilt** (01.12.2026, DESIGN-Regel „Die Tore am Gateway"). Bisher prüfte
  `abruf.rs` nur den **Namen** — ein Name, der auf eine private Adresse zeigt,
  kam durch. Jetzt wird vor **jedem** Verbindungsaufbau aufgelöst und geprüft,
  auch vor jedem Umleitungssprung (eine Umleitung ist ein Zielwechsel).
  Schalter: `wahl.json` → `netz.dns_pruefung`, **Vorgabe an**; ist er aus,
  liefert die Prüfung „nicht geprüft", und das wird gesagt statt verschwiegen.
  Ein ausdrücklich freigegebener Host hat Vorrang — sonst wäre ein lokales
  SearXNG unbenutzbar.
  **Was das nicht leistet, und warum:** ureq löst beim Verbinden erneut auf;
  die Verbindung an die geprüfte Adresse zu binden bräuchte einen eigenen
  Resolver-Haken, den die Bibliothek in dieser Fassung nicht anbietet. Das
  Zeitfenster dazwischen bleibt und steht im Code.
  Belege: `cargo test chimera-gateway` 618 ok, davon 5 neue in `stufe4_tests`.
  **Die Gegenprobe war zuerst wertlos und wurde gemessen:** über `durchgang`
  blieb der Test grün, als ich den Aufruf aus `holen` entfernte — er war grün
  aus dem falschen Grund (die Freigabe verweigerte schon vorher). Erst der
  Test direkt an `holen` wird rot, wenn die Zeile fehlt.
- **Dieselbe Sorte Fund beim Umleitungsschutz der Suche.** `max_redirects(0)`
  war eingebaut, aber **unbewacht**: die Zeile entfernt, alle 29 Suche-Tests
  blieben grün. Jetzt gibt es einen Test mit einem Server, der sich selbst
  umleitet und **mitzählt**, wie oft er gefragt wurde — ohne die Zeile folgt
  der Client, der Test wird rot.
- **`github_git.rs`: Zielwache vor dem `git`-Start.** Die Adresse wird gebaut
  (`https://github.com/<owner>/<repo>.git`) — vor dem Start wird geprüft, dass
  der Host wirklich `github.com` ist. Ein fremder Host, eine Anmeldung in der
  Adresse oder ein fehlendes Schema bricht ab, statt zu starten. Fest
  eingebaute Ziele gehen damit durch dasselbe Urteil wie alles andere
  (4 neue Tests).

- **`dns.rs` — das Gateway löst Namen selbst auf** (01.12.2026, Auftrag smilez:
  *„wenn wir in Chimera Gateway einen Resolver integrieren …"*). Ein kleiner
  DNS-Client ohne Fremdbibliothek: A und AAAA über UDP, CNAME-Ketten werden
  verfolgt (bis vier Sprünge), das TC-Bit wird **erkannt und gemeldet** statt
  eine halbe Liste zu liefern.
  Damit hat das Gateway die Wahl, **wen** es fragt: `CHIMERA_DNS_SERVER` oder
  der erste Eintrag aus `/etc/resolv.conf`. Es lauscht dabei auf **nichts** —
  es gibt keinen Socket, den ein anderer Prozess ansprechen könnte.
  **Grenzen, im Kopf der Datei benannt:** kein TCP-Rückfall bei abgeschnittenen
  Antworten, kein DNSSEC, kein Cache. Ein Schutz gegen einen manipulierten
  DNS-Server ist damit **nicht** erreicht — das bleibt eine eigene Entscheidung.
  `ziel::aufloesen()` fragt zuerst diesen Client, sonst den Systemauflöser.
  Belege: 6 Tests in `dns::` (Paketform, A-Antwort, NXDOMAIN, TC-Bit, kaputte
  Pakete werden abgelehnt statt geraten).
- **`suche.rs` folgt keinen Umleitungen mehr still.** Der Agent hatte kein
  `max_redirects` — ureq folgte bis zu fünf Sprüngen, ohne dass irgendwo ein
  Ziel beurteilt wurde. Jetzt: `max_redirects(0)`, und ein 3xx wird als
  benannter Fehler zurückgegeben, mit dem Hinweis, die neue Adresse in der
  Suchquelle einzutragen. (DESIGN, Regel „Die Tore am Gateway", Stufe 5.)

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
  chimera-tor` 595 ok.
- **Tailscale-Authkey eintragen und verbinden — aus einer Maske, nicht aus dem
  Chat** (smilez, 29.11.2026: *„die Maske kann es doch direkt an den Halter von
  Passwörtern und Tokens durchreichen"*). Der Authkey geht über eine neue
  Maske im Reiter „Netz" in die Geheim-Ablage
  (`config/geheim/tailscale/authkey`, 0600) — derselbe Weg wie SSH-Passwort und
  GitHub-Token. `verbinden` ruft `tailscale up` und übergibt den Schlüssel über
  **`TS_AUTHKEY`**, nicht als Argument (`ps` würde ihn sonst zeigen). Die
  Oberfläche erfährt nur, *ob* einer hinterlegt ist; Löschen ist ein eigener
  Knopf. `--login-server` für eigenes Headscale ist ein optionales Feld (eine
  Adresse ist kein Geheimnis) und wird auf `http(s)://` geprüft, **bevor**
  irgendetwas gestartet wird.
  Das geht ohne neue Rechte: das Gateway ist seit 13.11. `operator` von
  `tailscaled` (am 29.11. gemessen: `"OperatorUser": "chimera-tor"`, Socket
  0666), `tailscale up`/`down` lief also schon.
  Beleg: `cargo test chimera-tor` **595 ok**, vier neue Fälle — ablegen/lesen/
  löschen mit Modusprüfung 0600, vier unbrauchbare Werte abgelehnt, „ohne Key
  sagt es was fehlt", und Login-Server ohne Schema abgelehnt *vor* dem
  Prozessstart.
- **Der GitHub-Token lässt sich sperren, und ein Vollzugriff-Token braucht
  kein festes Repository** (smilez, 29.11.2026). Sperren heißt: der Token
  bleibt liegen und wird **nicht benutzt** — `git` bekommt ihn dann gar nicht
  erst über `GIT_ASKPASS`, `push` und `klon` nennen den Grund. Umkehrbar und
  idempotent; Löschen bleibt der getrennte Weg. Dazu darf das Ziel jetzt
  **pro Aufruf** mitkommen (`push` mit `repo`), geprüft mit derselben
  Formprüfung wie beim Speichern — damit taugt ein Token für alle
  Repositories, ohne dass eines fest eingetragen ist. Ohne Ziel und ohne
  gespeichertes Repository bleibt es beim alten Fehlertext; geraten wird
  nichts.
  Beleg: `cargo test chimera-tor` **588 ok**, darunter drei neue Fälle —
  `sperren_laesst_den_token_liegen` (sperren, zweimal sperren, freigeben,
  Token danach unverändert da), `gesperrter_token_wird_nicht_benutzt`
  (push und klon sagen „gesperrt", nach dem Freigeben nicht mehr) und
  `ziel_darf_pro_aufruf_kommen` (`-x/y` und `ohne-schraegstrich` werden
  abgelehnt, bevor eine Adresse gebaut wird).
- **Modul 28 setzt `psi=1` in die Kernel-Kommandozeile** (29.11.2026).
  `speicherlage.rs` misst den Speicherdruck über `/proc/pressure/memory`; die
  Datei gibt es nur mit `psi=1` beim Start. Auf dem Pi stand der Parameter von
  Hand in `/boot/firmware/cmdline.txt` (mit Sicherung daneben) — ein frisch
  aufgesetztes Gerät hatte ihn nicht und fiel still auf MemAvailable zurück.
  Der Schritt hängt das Wort **nur an** (bestehender Text bleibt Zeichen für
  Zeichen vorne), sichert vorher mit Zeitstempel ins Manifest, setzt genau
  eine Zeile voraus, liest nach dem Schreiben nach und ist idempotent („steht
  schon" → nichts tun, keine zweite Sicherung). Der Rückbau
  (`uninstaller/steps/28-remove-psi.sh`) nimmt **nur das Wort** heraus —
  andere Parameter des Nutzers bleiben stehen. Kein Neustart durch den
  Installer: PSI ist eine Startoption.
  Beleg: `installer/tests/test-psi.sh` 39 ok, darunter eine
  **Fehlereinspeisung** (Schreibvorgang schreibt „kaputt" → der Nachweis muss
  rc 1 melden; ohne ihn wäre das ein stiller Erfolg);
  `counter-check-psi.sh` 6/6 rot (Sicherung entfernt, Idempotenz weg,
  mehrzeilige Datei angefasst, Teilstring statt Wort, Wort vorne angehängt,
  Nachweis abgeschaltet). Portabilität: reines ASCII, keine Bashismen.
- **Dateiwerkzeuge sehen das ganze Zuhause** — Rückfall vom selben Tag
  behoben: weil die Werkzeuge im Dienst liefen, aber als Wurzel nur den
  Arbeitsordner hatten, war `data/gedaechtnis` unerreichbar. Gelesen wird
  jetzt im Zuhause, **geschrieben nur in `arbeit`, `gedaechtnis` und
  `skills`**; Sitzungsablage, Einstellungen und `config` bleiben tabu.
  Beleg: `cat …/gedaechtnis/GRUNDLAGEN.md` als Dienstnutzer → lesbar;
  Schreibversuch nach `config/` → „liegt ausserhalb der schreibbaren Baeume".
- **Warnungen erreichen jetzt auch die Statuszeile** (Befund 28.11.2026:
  `statusline.QUELLEN` kannte `hitze`, aber **kein** Codepfad rief es;
  `speicher` fehlte dort ganz — die LED warnte, die Zeile schwieg). Neue
  Quelle `speicher` (Rang 950, eigener roter Stil), und `hitze_takt` sowie
  `speicher_takt` legen ihre Warnung beim **Übergang** auf die Zeile und
  nehmen sie beim Ende zurück. Die Laufzeit (300 s) ist ein Netz: fällt die
  Rücknahme aus, verfällt die Zeile von selbst, statt für immer zu stehen.
  Der Katalog der Zeile steht jetzt ebenfalls in Zehnern (1000 … 100) —
  dieselbe Regel wie bei der LED, damit zwischen Nachbarn Platz bleibt.
  Beleg: `tests/test_statuszeile_warnung.py` 16 ok,
  `tests/gegenprobe_statuszeile_warnung.py` 3/3 rot (Quelle weg, Rückweg weg,
  Laufzeit weg); alle `tests/test_*.py` grün.
- **Warnton und LED rot bei knappem Speicher** (DESIGN: „Warnton, LED rot").
  Beim **Übergang** in den Zustand `speicher` — nicht bei jeder Messung —
  legt der Dienst die LED auf rot/pulsierend (neue Quelle `speicher`, Rang 95)
  und spielt drei kurze Töne über `aplay`. Beides darf scheitern, ohne die
  Warnung zu verlieren.
  Beleg: `tests/test_speicher_alarm.py` 10 ok (rote LED mit 20 s Laufzeit,
  drei Töne, genau EINE Meldung; ohne `aplay` bleibt die LED stehen).
- **`/tmp` ist auf 128 MiB gedeckelt — hart** (Entscheidung smilez 27.11.2026:
  *„Deckel auf 128 MB"*, nach der Messung bewusst die harte Variante). Auf dem
  Pi war `/tmp` eine tmpfs mit **8,2 GiB** Obergrenze auf **462 MiB** RAM: ein
  einzelner Fehlgriff füllte RAM und Auslagerung, und der OOM-Killer traf
  irgendwen statt den Verursacher. Neues Modul 26 (`installer/lib/tmp.sh`,
  `installer/steps/26-tmp.sh`) ändert **nur die fstab-Zeile** (alle anderen
  Optionen bleiben), merkt die alte Zeile im Manifest, hängt `/tmp` sofort neu
  ein (`mount -o remount`) und **liest in `/proc/mounts` nach**, statt dem
  Rückgabewert von `mount` zu glauben. Ist `/tmp` keine tmpfs, wird nichts
  angefasst. Gegenstück: `uninstaller/steps/26-remove-tmp.sh`.
  **Messung, die die Entscheidung trägt** (Pi, 27.11.): eine tmpfs mit
  `size=128M` nimmt genau 134 217 728 Byte auf, danach ENOSPC — `size=`
  begrenzt die Dateigröße, **nicht** die Lage der Seiten. „Was drüber geht,
  geht in den Swap" ist mit tmpfs nicht zu haben; das ist der Grund, warum der
  Deckel hart ist und warum das hier steht.
  Beleg am Pi: `findmnt /tmp` → `size=131072k`, fstab → `size=128M`, Dienste
  aktiv, Installer „14 Modul(e), ohne Fehler" (`install-20261127-014128.log`).
  Tests: `installer/tests/test-tmp.sh` 40 ok, `counter-check-tmp.sh` 5/5 rot.
- **Speicherwacht: messen, sofort sichern, fragen — nicht eingreifen** (smilez
  26.11.2026: *„logs und tempfs sollen aber sofort, vor User Antwort gesichert
  werden, da es kein invasiver Eingriff ist"* / *„invasive Eingriffe nur auf
  Rückfrage und Freigabe durch HITL"*). `speicherwacht.rs` misst den größten
  RSS-Verbraucher (`/proc/<pid>/statm` + `comm`, Ausnahmen PID 1, `chimera*`,
  `systemd*`, `kworker*`), sichert `/run` und `/tmp` ohne Rückfrage
  (Tiefe ≤ 6, ≤ 8 MB je Datei, Sockets ignoriert) und baut nur einen
  **Vorschlag** (`prozess_pausieren`, Ziel `name pid`) — ausgeführt wird nichts.
  Mojo nennt bei knappem Speicher den Verbraucher samt Vorschlag im Befund
  (`speicher.knapp`), dazu die Befunde `kernel.oom`, `kernel.panik` und
  `temperatur` (70 Warn / 80 Fehler); **nicht messbar ist nie „ok"**.
  Beleg am Pi: `Sicherung: 385 Dateien, 9043375 Bytes`,
  `temperatur: [ok] CPU: 41.9 Grad`, `kernel: [..] Kernel-Protokoll nicht lesbar`.
- **Die LED buchstabiert Zustandsnamen in Morse** (smilez 26.11.2026: *„der Code
  soll den Namen des Fehlers, zB oom oder Kernel Error, in morse auf der Led
  ausgeben … nicht hard Codes"*). `morse_name()` übersetzt den Namen
  buchstabenweise (`oom` → `--- --- --`), `muster("morse:kernel_panik")` ist die
  Naht für jede Quelle; `_` trennt **Wörter** (7 Einheiten), nicht Buchstaben.
  Quellen `oom`, `kernel_panik`, `halt_and_catch_fire` zeigen ihren Namen;
  `op "led"` kann Quelle und Muster von außen setzen und **nur lesen**
  (Tastgrade der drei SoftPWM-Kanäle).
  Beleg am Pi: `kernel_panik` gemessen als `…11111111111111 000 111 000…` —
  Strich (14 Bilder), Pause, Punkt (3), Pause; Verhältnis 3:1.
  Tests: `test_led` 64 ok, `test_led_morse` 40 ok, `gegenprobe_led` 11/11 rot.
- **LED-Muster als Daten, mit Morse und SOS** (smilez 26.11.2026: *„led.py
  muss alle Farben kennen die diese Led anzeigen kann! und alle denkbaren
  Muster. auch sos und das Morsealphabet"*). Neues Modul
  `display/led_muster.py`: Muster sind Listen aus `(an_ms, aus_ms)`, Morse
  wird aus einer Tafel (A–Z, 0–9) erzeugt — `sos` **ist** `morse("SOS")`,
  kein eigener Rhythmus. Unbekannte Zeichen und Muster werden **benannt**
  abgelehnt, nie verschluckt oder ersetzt; `farben_pruefen()` sagt, ob die
  Hardware die Farbe kann (einfarbige LED: nur an/aus).
  Beleg: `tests/test_led_muster.py` 27 ok, `tests/gegenprobe_led_muster.py`
  3/3 rot.
- **Denkgesicht `THINKING` mit zwei gegenläufigen Zahnrädern** (smilez
  25.11.2026: *„es fehlt ein thinking mood mit drehenden zanrädern … 2
  gegenläufige über Kopf, in Denkblase möglich?"*). Neuer Ausdruck, neuer
  Zubehörtyp `denkblase` (Wolke aus überlappenden Kreisen mit Schweif zum
  Kopf) und `zahnrad_winkel(frame, richtung)` — der Winkel hängt am
  **Bildzähler**, nicht an der Uhr, das zweite Rad läuft gegenläufig
  (`richtung = −1.35`). `denkt` wählt `THINKING` zuerst, `CURIOUS` bleibt
  Rückfall. Beleg: `tests/test_denkblase.py` 12 ok,
  `tests/gegenprobe_denkblase.py` 2/2 rot (stehende Räder, `denkt` ohne
  THINKING).
- **`SPEICHER`: eigener harter Zustand für knappen Arbeitsspeicher** (smilez
  25.11.2026: *„wir brauchen einen für RAM voll / oom Warner"*). Ausdruck mit
  hängenden Lidern, Schweiß, orange; `app.speicher_stufe(mb, war)` entscheidet
  mit Hysterese (Warnung unter 60 MB verfügbar, Ruhe ab 90 MB), der Dienst
  meldet den Zustand im 30-s-Takt an Gesicht, Statuszeile und LED. Nicht
  messbar ist **kein** Alarm. Beleg: `tests/test_speicherwacht.py` 14 ok,
  `tests/gegenprobe_speicherwacht.py` 3/3 rot.
- **Status-Tab zeigt Arbeitsspeicher und RAM-Disk getrennt** (smilez
  25.11.2026: *„echt RAM Verbrauch und ram durch ramdisk belegt … getrennt
  darstellen"*). „Arbeitsspeicher (Prozesse)" rechnet `MemTotal −
  MemAvailable − Shmem`, die neue Zeile „RAM-Disk (tmpfs)" zeigt `Shmem`.
  Fehlt das Feld, gibt es **keine** Zeile — eine 0 wäre eine Behauptung.
  Beleg: zwei neue Rust-Tests (Aufteilung 412/100 MiB, „ohne Shmem eine
  Zeile"), Status-Tests 23 ok.
- **Kanalhinweis und Gesichtsausdruck sind eigene Systemmeldungen** (smilez,
  16.11.2026: *„Kanal im prompt aber nicht als prompt Text, sondern als
  system Meldung, Gesicht nur opt-in der Antwort ausgeben, als Systemmeldung
  behandeln"*). Bisher klebte beides am Nutzertext
  (`f"{channel.hint()}\n\n{text}"` bzw. `prompt + "\n\n[Gesicht: …]"`):
  das Fenster musste den Prompt wieder zerlegen, und das Modell sah den
  Ausdruck als Teil der Frage. Jetzt hängt `Loop._run` an: `user`(Frage) →
  `system`(Kanal) → `system`(Gesicht). Die Ablage schreibt sie als
  `{"art": "system", "rolle": "system", "inhalt": …, "quelle":
  "kanal|gesicht"}` und gibt sie beim Abspielen als `role: system` zurück;
  der Marker `_quelle` wird vor dem Ablegen aus dem Verlauf entfernt (er
  wäre für die Anbieter-API ein fremdes Feld). Das Fenster zeigt sie über
  den vorhandenen Haken „Systemtext" (`blaseSichtbar()` in `chat.js`).
  **Anthropic:** `_system_nach_oben` hebt sie in den Top-Level-`system`-Text
  — `messages` darf dort nur `user`/`assistant` führen (sonst HTTP 400).
  **Verdichten:** Eine Systemmeldung ist kein Rundenbeginn, der Schnitt
  bleibt an der Runde. Am Pi gegen DeepSeek vorher gemessen: Systemnachrichten
  werden vor **und** nach der Nutzernachricht angenommen. Tests:
  `tests/test_systemmeldungen.py` 20 ok, JS `chat_eingabe.mjs` 26 ok,
  `tests/gegenprobe_systemmeldungen.py` 9/9 rot.
- **Selbstauskunft als Werkzeug `selbst`** (Befund smilez 16.11.: *„die
  vorschläge des modells die schon gebaut waren, könnte es aber nicht sehen,
  sonst hätte es sie nicht vorgeschlagen … bitte die ursache prüfen und
  beheben“*): Der Systemprompt sagte dem Modell nur, dass es ein Gerät mit
  einem Gesicht ist — über den eigenen Stand erfuhr es nichts, also schlug es
  vier längst gebaute Funktionen als Verbesserung vor. Neu liefert `selbst`
  Fassung und Gerät, die Werkzeugliste der Toolbox, die Zahl der
  Gesichtsausdrücke, den Freigabemodus je Werkzeug (vom Gateway), die offenen
  Türen, die neuesten Einträge aus `CHANGELOG.md` („Schon gebaut") und die
  offenen Titel aus `docs/ROADMAP.md` („Offen", Gesamtzahl gegen Auszug).
  Gelesen wird aus dem laufenden System, **nicht** aus einer gepflegten
  Datei — eine `system.md` würde genau so veralten wie die zwei
  ROADMAP-Leichen, die am selben Tag auffielen. Im Prompt stehen drei Sätze
  (Ort, Inhalt, „ein Vorschlag für Gebautes ist ein Fehler"); ein Absatz
  dort wäre nach 5q in jeder Runde Cache und Tokens. Was nicht messbar ist,
  wird als „nicht messbar" benannt. `tests/test_selbstbild.py` 25 ok,
  `tests/gegenprobe_selbstbild.py` 6/6 rot.
- **Systemtext im Chat ein-/ausblendbar** (Befund smilez 16.11.: *„in der
  chatbubble wieder die system Nachrichten … die sollten ein-/ausblendbar
  sein“*): Der Dienst stellt jedem Auftrag den Kanalhinweis voran und hängt
  den Gesichtsausdruck an — beides steht so im Verlauf. Jetzt trennt
  `zerlegen()` die `[…]`-Blöcke vom eigenen Text; sie sind **standardmäßig
  aus** und lassen sich über „Systemtext“ in der Kopfzeile zeigen (Merker je
  Gerät). Reine Funktion, an der echten Datei geprüft (7 Fälle).
- **„Helligkeit jetzt“ — vorübergehend, nur für die aktuelle Zone**
  (smilez 15.11.: *„ein davon abgekoppelter Helligkeitsschalter der nur die
  aktuelle Tageszeit Zone regelt, evtl sogar nur temporär bis zum nächsten
  Tag/Nacht Wechsel und dann wieder die im Tag/Nacht Modus eingestellte
  Dimmstufe nimmt“*): neuer Wert `helligkeit_jetzt` samt `_bis` und `_zone`
  in derselben Ablage. `get_display()` ersetzt damit **nur** den Wert der
  Zone, in der er gesetzt wurde, und nur bis zum nächsten Wechsel — danach
  gilt wieder die Dimmstufe aus dem Avatar-Reiter. Die Zone rechnet
  `einstellungen.zone()` mit der Regel des Renderers (`_is_night`); 0 ist ein
  gültiger Wert, deshalb löscht `"zurueck"` die Überlagerung. Kein zweiter
  Faden, kein zweiter Timer: der Renderer fragt `get_display()` wie bisher.
- **Eingabe im Chat ist ziehbar und wächst mit** (Auftrag smilez: *„den
  prompt Bereich manipulierbar, dynamisch nach oben vergrösserbar machen"*):
  Griff über dem Formular (Ziehen nach oben macht die Eingabe höher), Text
  wächst mit bis 60 % der Fensterhöhe, nie unter die gezogene Höhe; die Höhe
  wird je Gerät im Browser gemerkt. Reine Rechnungen `eingabeHoehe` und
  `griffHoehe` in `chat.js`.
- **Modul „Avatar" mit Frisur, Haarfarbe und Kontrast** (15.11.2026, Auftrag
  smilez: *„Feld ‚Anzeige' in ‚Avatar' umbenennen … die Auswahl der Haare
  (von noisy übernehmen was geht) … manuelle Vorschau"*): Die Kennung bleibt
  `anzeige` (Manifest, Recht, Pfad, Spiegeldatei) — nur die Beschriftung im
  Menü und auf der Seite heißt jetzt **Avatar**. Daneben, rechts vom Gesicht,
  liegen die Einstellungen: Frisur (neun Werte, aus den
  `draw_hair_*-Methoden` des Renderers, die aus dem Noisy-Port schon da
  waren), Haarfarbe (Farbwähler) und Kontrast für helle Räume.
  **Ein Schreiber:** der Dienst, `einstellungen/avatar.json` in seinem
  Benutzerbereich (`os.replace`, 0644, Vorgaben bei kaputter Datei **mit
  Hinweis**). Das Gateway reicht nur durch — neue Ops `avatar_lesen`,
  `avatar_setzen` über den Sitzungs-Socket, neue Routen
  `GET/POST /api/anzeige/einstellung` mit dem neuen Recht
  `anzeige-schreiben`. Kein Neustart nötig: der Renderer liest die Werte über
  `state.rt` beim nächsten Bild.
  **Kostüm-Regel:** Jeder mitgelieferte Ausdruck setzt `hair.color` — die alte
  Bedingung „Ausdruck hat keine eigene Farbe" lief deshalb immer ins Leere und
  der Farbwähler wäre ein Bedienelement ohne Wirkung gewesen. Jetzt gilt: Wer
  im Ausdruck eine eigene **Frisur** nennt, stellt damit den ganzen Haarschnitt
  (`CLASSIC` trägt eine weiße Perücke); sonst gilt die Einstellung.
  **Der Renderer liest nachsichtig** (`_rt_wert`): `rt` ist nicht mehr Noisys
  volle `RuntimeConfig`, und ein fehlendes `get_speed()` darf bei zwei Bildern
  je Sekunde nicht zum Ausfall werden.
- **Vorschau eines Ausdrucks aus dem Browser** (15.11.2026): `POST
  /api/anzeige/vorschau {name}` und `GET /api/anzeige/ausdruecke`. Die Dauer
  entscheidet eine reine Funktion (`render/einstellungen.py`): ein Ausdruck
  **mit** `dauer_s` läuft **einmal ganz** (die `BONG`-Regel vom 15.11.),
  ein Dauerzustand **30 s**, dann zurück. Der Ablauf ist der des Renderers
  (`mood_bis`) — kein zweiter Timer. Die Seite sagt vor dem Klick, was
  passieren wird.
- **Tab-Symbol und Anmeldemaske im Rahmen** (15.11.2026, zwei Meldungen von
  smilez): Der Tab hat jetzt ein Symbol als `data:image/svg+xml` (keine
  zusätzliche Route, kein 404). Und die Anmeldung liegt nicht mehr **im**
  Modulbereich: `zeigeModul` leert nur noch `#buehne`, Anmeldung und
  Einrichtung sind Geschwister davon. Ein 401 aus irgendeinem Aufruf baut die
  Module ab (ihr `disconnectedCallback` hält die Abfragen an) und zeigt die
  Maske mit dem Grund „Sitzung abgelaufen"; ein 409 führt zur Einrichtung
  statt zu einem Fenster, in dem nichts mehr geht.
- **Vorschau ohne Gerät** (15.11.2026): `tools/vorschau.py` zeichnet einen
  Ausdruck in Panelgröße als PNG — mit demselben `NoisyRenderer`, der auch
  auf dem Pi zeichnet (`NullPanel` statt Whisplay), also kein zweiter
  Zeichenweg. `--mood ROCK` nimmt einen Namen aus der Bibliothek
  (Groß/klein egal), `--datei eigener-ausdruck.json` prüft einen eigenen
  Ausdruck (`validate`) und zeigt ihn, `--liste` nennt alle Namen,
  `--bilder N` ergibt einen Streifen für die Bewegung. `--seed` macht ihn
  wiederholbar; `--breite/--hoehe` folgen der Panelregel (240×280 ist die
  Whisplay-Vorgabe, nicht die Wahrheit). Unbekannter Name, kaputtes JSON
  oder eine ungültige Datei enden mit **benanntem Grund** und ohne Datei.
  Das Werkzeug steht in `docs/CLI.md`.
  **Der Fund, den es gleich gefunden hat:** `draw_free_shapes` — der
  Zeichner für die vom Modell erfundenen Formen (`mood/draw.py`, Regel 1a) —
  war seit dem Einbau **nie aufgerufen** worden. Die Formen wurden geprüft,
  in den Mood gelegt und dann nicht gezeichnet: „gültig" hieß nicht
  „sichtbar". Jetzt zeichnet `render()` sie in vier Ebenen
  (`behind`/`body`/`face`/`front`), an den Stellen, die `LAYERS` nennt.
  Das ist der erste Fall, in dem die Vorschau ohne Gerät einen Fehler
  gefunden hat, bevor ihn jemand auf dem Pi gesehen hätte.
- **Anzeigespiegel** (15.11.2026, Auftrag smilez: *„das Gesicht … im
  Chatfenster oben rechts spiegeln"*): neue Regel „Anzeigespiegel" im DESIGN
  mit eigenem Entwurf, dazu die Umsetzung in drei Schichten.
  *Schreibseite:* `display/spiegel.py` veröffentlicht den Puffer, den das
  Panel ohnehin gerechnet hat (`Panel.bild_bytes`, neu für Whisplay,
  NullPanel und NachholPanel), nach `/run/chimera/anzeige/bild` — 32 Byte
  Kopf (Kennung, Fassung, Format, Breite, Höhe, Zähler) plus RGB565, also
  **134 400 Byte** je Bild bei 240×280 (zwei Byte je Punkt, nicht drei).
  Geschrieben wird nach `bild.neu` und atomar umbenannt: ein Leser sieht nie
  ein halbes Bild. Ein **gleiches** Bild wird nicht erneut veröffentlicht —
  der Zähler bleibt stehen. Fehler werden **einmal** genannt, nicht im
  Bildtakt. Abschaltbar über `CHIMERA_SPIEGEL=0`.
  *Gateway:* neues Modul `anzeige` mit dem Recht `anzeige-lesen` und
  `GET /api/anzeige/bild?seit=<Zähler>` — unverändert heißt `204` ohne ein
  Byte; sonst die Datei Byte für Byte. Fehlt das Bild, antwortet die Route
  `503` mit benanntem Grund, nicht mit einem schwarzen Rechteck (Regel 8a).
  **Kein WebSocket:** `tiny_http` kann keine, eine Fremdbibliothek verstößt
  gegen Regel 14, und der Chat fragt seit jeher ab (`/api/chat/strom?seit=`).
  *Oberfläche:* Element `<chimera-anzeige>` (Modul `anzeige`) wandelt RGB565
  im Browser nach RGBA und liegt **fest** über dem Verlauf (Vorgabe smilez:
  *„das Gesicht muss immer da liegen bleiben, wo es abgelegt wird … der Text
  muss darum herum scrollen"*) — oben rechts startend, per Zeiger auf beiden
  Achsen verschiebbar, Lage im Browser gemerkt. Blasen, die es überdecken,
  bekommen auf seiner Seite einen Rand in seiner Breite und brechen um
  (Rechnung je Anzeigebild, `ChimeraChat.weichtAus`); ein `float` flösse mit
  dem Text mit, `position: fixed` ließe den Text darunter durch. Der Chat schaltet es
  über einen Haken im Kopf ein und aus (Merker im Browser, Ansichts- und
  keine Geräteeinstellung); das Skript des Moduls wird bei Bedarf
  nachgeladen. Der Abruf läuft **nur im aktiven Reiter**: `disconnectedCallback`
  hält ihn an, zusätzlich pausiert er bei `document.hidden`.
  *Nebenbei:* `#liste` im Chat ist jetzt Blockfluss statt Flex, das Gesicht
  liegt in einer eigenen Bühne darüber — in einem Flex-Container kann keine
  Blase schmaler werden, ohne die anderen zu verschieben. Der Dienst bekommt ein
  eigenes `RuntimeDirectory=chimera/anzeige` (sonst gehörte `/run/chimera`
  `root:root` und der Spiegel wäre still aus).
- **Obere Infoleiste und ehrliche Kennwerte** (15.11.2026, Auftrag smilez):
  neue Regel „Anzeigefelder" mit zwei Leisten — `seite="oben"` in
  `display/feld.py`, `StatusLine` zeichnet beide (oben an Zeile 0, unten am
  Rand) und die Höhe eines Bandes darf das Feld begründen (`hoehe_fuer`).
  Neues Feld `display/felder/oben.py`: **Temperatur mit Ampelfarbe**
  (grün < 50 °C, gelb ab 50, rot ab 65, Grenzen als reine Funktion
  `farbe_fuer`) und die zwei **Sprachsymbole** (Mikrofon, Lautsprecher) —
  durchgestrichen, solange aus. Der Modellname unten ist **zentriert,
  bricht um und bekommt dann die doppelte Höhe**; ein Name ohne Leerzeichen
  wird hart geteilt statt gekürzt (vorher lief er links über den Rand).
- **`audio_schalter.py`** (15.11.2026, smilez: *„wir schalten einfach hart
  per Software Mic und audio ab wenn unbenutzt und an wenn benutzt"*): am
  Whisplay-HAT gibt es **keinen** Mute-Schalter (gemessen: nur `mic` und
  `speaker`, beide nur Lautstärke) — „aus" heißt 0 %, „an" der gemerkte Wert
  (`mit_lautsprecher` für den Erinnerungston, `alles_aus` beim Dienststart).
  Gibt es einen echten Mute-Schalter (`pswitch`/`cswitch`), wird der benutzt
  — er ist schneller und lässt die Lautstärke stehen; sonst fällt der
  Schalter auf Lautstärke 0 % zurück. **„Set and forget"** (smilez,
  15.11.2026): Die Lautstärke wird einmal eingestellt und liegt in
  `config/audio.json`; geschaltet wird danach nur noch an/aus, damit nach
  einem Neustart nicht auf einen Vorgabewert gesprungen wird.
  Fehler werden gesagt (`letzter_fehler`), nicht verschluckt.
  **Keine Kanalwahl in Software**: Das linke Mikro klirrt, aber das ist seit
  11.10.2026 gemessen (`displays/mikro.py`, Modul 46) — auf dem Gerät liegt
  dafür `chimera_mikro` mit nur dem guten Kanal. Aufnahme öffnet dieses Gerät
  (`AUFNAHME_GERAET`), statt eine zweite Wahrheit zu pflegen.
- **Selbsttätige Aktionen (Ambiente)** (15.11.2026, Auftrag smilez: *„ab und
  zu Bing rauchen oder Joint rauchen, morgens Kaffee trinken"*): neues Modul
  `agent/ambiente.py` — Fenster nach Tageszeit (06–10 Kaffee/Gähnen/Strecken,
  10–18 ROCK/MUSIC/CHILL, 18–23 BONG/JOINT/CHILL, 23–06 Ruhe), Mindestabstand
  20 min, 90 min Sperre je Ausdruck, Auslösung mit 35 % je fälligem Takt.
  Gewählt wird nur, wenn **nichts läuft** (`Session.busy`, `Face.laeuft`) und
  nur, was die Bibliothek wirklich hat. Eingehängt in die bestehende 30-s-
  Schleife von `__main__.dienst` — kein zweiter Faden. Unterschied zu Noisys
  Vorbild (`noisy_orchestrator.py:712-772`) ist im DESIGN begründet: dort
  kein Abstand, keine Sperre, keine Rücksicht auf laufende Ausdrücke.
- **`Face.laeuft`** (15.11.2026): sagt von außen, ob ein endlicher Ausdruck
  gerade Zustände sperrt — die Bedingung, an der Ambiente und ehrlicher
  Zustand hängen.
- **Verbrauch: eigene Zählung und Abrechnung nebeneinander** (15.11.2026,
  Auftrag smilez „ohne Grafana"): neues Modul `verbrauch.rs` —
  `op: verbrauch_notieren` (der Dienst meldet je Umlauf Tokens, Tag kommt
  aus seiner Ortszeit) und `op: verbrauch_lesen`, Ablage
  `state/verbrauch/JJJJ-MM-TT.json` (je Tag und Modell, 0640, atomar).
  Python reicht den `verbrauch`-Block jeder Antwort jetzt durch
  (`Reply.verbrauch` → `Result.verbrauch` → `Turn.verbrauch`), statt ihn
  wegzuwerfen. Die Abrechnungsseite kommt aus dem **Kontostand-Verlauf**
  (`state/quota/<id>-verlauf.json`, Ringpuffer 500 Stände), weil DeepSeek
  keinen Usage-Endpunkt hat; `quota::veraenderung` rechnet die Abnahme je
  Währung. `/api/verbrauch` und ein Reiter „Verbrauch" im Modul „Konten"
  zeigen beides nebeneinander — Tabelle plus CSS-Balken, keine Bibliothek.
  Am Pi belegt: 1 Aufruf, 12 613 Eingabe / 2 Ausgabe, 12 416 Cache-Treffer.
- **Kurse höchstens zweimal am Tag** (15.11.2026): `KURS_FRISCHE_S` = 12 h;
  ein erzwungener Abruf (Knopf „Neu holen") hält zusätzlich
  `KURS_MINDESTABSTAND_S` = 10 min ein — die Kursquelle ist fremd.
- **Guthaben erscheint in Euro, Kurse stehen oben** (15.11.2026, Auftrag
  smilez): `quota::kurse` holt die EZB-Referenzkurse über
  `api.frankfurter.dev` (USD/CNY gegen EUR, kein Schlüssel), legt sie in
  `state/quota/kurse.json` (0600, 12 h frisch) und rechnet an **einer**
  Stelle um (`quota::mit_euro`): je Pool `euro`, `euro_aufgeladen`,
  `euro_geschenkt`, je Anbieter `summe_euro` — aber nur, wenn **alle** Pools
  einen Kurs haben; sonst gibt es keine Summe statt einer zu kleinen.
  `konten.js` zeigt den Originalbetrag mit dem Euro-Wert in Klammern, die
  Kurszeile über den Karten mit Datum der Quelle, und „Gesamt" je Anbieter
  (DeepSeek: USD + CNY, weil beide dasselbe Konto zahlen). Das Werkzeug
  `guthaben` sagt dieselben Euro-Werte an (Komma, wie gesprochen). Am Pi
  belegt: Kurse vom 13.11. (USD 0,904814 · CNY 0,135615), DeepSeek CN¥43,33
  ≈ 5,88 € und 6,98 USD ≈ 6,32 € → gesamt 12,20 €. Tests: cargo 490 (+5 in
  `quota`), `test_agent` 180.
- **Telegram im Web einrichten** (14.11.2026, Auftrag smilez): neues Modul
  „Telegram" (`web/module/telegram/`, Symbol ✈️, hinter „Fernzugriff") und
  die Gateway-Ops `stand`, `token`, `absender`, `erlaubt`, `loeschen`.
  `rust/crates/tor/src/telegram_einstellung.rs` legt Token und Positivliste
  in `config/geheim/telegram/einstellung.json` ab (**0600**, Besitzer
  `chimera-tor`, für den Agenten unlesbar). Der Nutzer tippt **nur** den
  Token: Die Server-Adresse ist fest, Bot-Name und Kennung kommen aus
  `getMe`, die Absender aus `getUpdates` zum Ankreuzen. Der Token wird
  **erst geprüft, dann gespeichert** (kein toter Eintrag), erscheint in
  keiner Antwort und wird in Fehlermeldungen geschwärzt. `telegram::konfig`
  liest zuerst die Ablage, dann die `.env` (Altinstallationen laufen
  weiter); eine kaputte Ablage ist ein Fehler, kein stiller Rückfall.
  Wirksam beim nächsten Start des Gateways — die Oberfläche sagt es.
  Tests: 8 neue in `telegram_einstellung` + 4 in `web::tests` (cargo 479);
  `rust/gegenprobe-telegram.sh` jetzt **20 Mutationen, alle rot**
  (u. a. toter Token wird abgelegt, `stand` verrät den Token, 0600 wird 0644,
  kaputte Ablage gilt als leer, Formprüfung entfällt).
- **Verdichten mit Verweis statt Zusammenfassung durch ein Modell** (Regel 8d,
  14.11.): `src/chimera/agent/verdichten.py` baut das verdichtete Fenster
  **mechanisch** — kein Modellaufruf, damit 0 Tokens und nichts erfunden.
  Ins Fenster kommen die Fundstellen („Zeilen a–b in `verlauf.jsonl`"), die
  **offenen Punkte** und **Entscheidungen wörtlich** (nie beschnitten) und die
  **letzten 3 Runden wörtlich**. Der Schnitt liegt **immer auf einem
  Rundenbeginn** — ein Werkzeugergebnis („Ergebnis von …") beginnt keine
  Runde, sonst zerriss eine Werkzeugrunde (Papier `analyse/OPENMINIS-MUSTER.md`
  §2.3, Punkt 7). Eine frühere Verdichtung im Kopf behält ihre **Verweise**
  (Abschnitt „Frühere Verdichtung"), sonst führt keine Spur mehr zu den ganz
  alten Zeilen. Neu: `Verlauf.zeilenbereich()` /
  `Ablage.nachrichten_zeilen(…, abstand=)` liefern die Zeilenspanne aus der
  Ablage; `Ablage.lesen_zeilen()` liest nur den gewünschten Bereich. Werkzeug
  **`nachlesen`** (höchstens 60 Zeilen je Aufruf, 600 Zeichen je Zeile) holt
  den Wortlaut zurück. `Agent._compact()` fragt kein Modell mehr.
  Tests: `tests/test_verdichten.py` 46 ok; Gegenprobe
  `tests/gegenprobe_verdichten.py` mit 14 Verfälschungen, **alle rot**.
  Drei davon haben den Test zuerst überführt: „Punkt A wörtlich" war grün,
  weil der Abschnittsanfang den Wortlaut ohnehin nennt; die Grenze von
  `nachlesen` wurde gegen ihre eigene Konstante geprüft; und der
  Rundenschnitt war an der Hilfsfunktion statt am Ergebnis gemessen.
- **Dritter Freigabe-Modus `offen_nach_vorschlag` und Vorschläge des Agenten**
  (Regel „Freigabe je Werkzeug auf Zeit", 14.11.): `positivliste` und `offen`
  bleiben, dazu ein Modus, in dem offen nur gilt, was der Nutzer **angenommen**
  hat. Der Agent bekommt genau eine Operation (`freigabe_vorschlag`, Werkzeug
  `freigabe_vorschlag` in `agent/tools.py`), die ausschließlich in die neue
  Liste `vorschlaege` schreibt (mit `herkunft: agent`, `seit`, `notiz`) —
  `pruefen` liest sie nie. Die Annahme über `freigabe_setzen` (`annehmen`/
  `verwerfen`, ein Ziel statt eines Schalters) trägt das Ziel in `positiv` ein;
  ein abgelehnter Vorschlag kommt **nicht** auf die Negativliste. Vorschläge
  gibt es nur im dritten Modus (`modus_keine_vorschlaege` sonst), höchstens 20
  je Werkzeug, und ein Teilauftrag wirft sie nicht weg. Negativliste gewinnt
  auch gegen eine Annahme — dann fällt der Vorschlag weg (er soll nicht
  liegen bleiben und später wirken). Web-Modul: dritter Knopf, Zustandstext
  „offen nach Vorschlag (n angenommen)" (nicht „offen"), Vorschlagsliste mit
  Annehmen/Verwerfen. Rust 467 Tests (12 neue in `freigaben`, 1 Werkzeug-Test),
  `gegenprobe-freigaben.sh` 16 Mutationen, alle rot; JS-Anzeigetest 32 ok,
  JS-Gegenprobe 9 ok.
- **Wahl auch in der CLI** (`chimera --anbieter`, `--modell`, `--denken`):
  Die drei Optionen schreiben in dieselbe `wahl.json` wie Web und Telegram —
  eine Wahl gilt der Sitzung, nicht einem Lauf — und jede Frage der
  Terminal-Tür schickt sie mit (`chimera.chat_wahl`: `lesen`, `setzen`,
  `auftrag`; Regeln prüft weiter das Gateway, kein zweiter Satz in Python).
  `None` heisst „nicht angegeben" und lässt das Feld stehen, `''` **löscht**
  es; ein abgelehnter Wert endet mit 2, statt still ohne Wahl weiterzulaufen.
  Die Telegram-Tür im Dienst (`bot/telegram.py`) schickt die Wahl ebenfalls
  mit — sie galt bisher nur dort, wo das Gateway die Tür führt. Tests:
  `tests/test_chat_wahl.py` (30), Gegenprobe 8/8 rot, `docs/CLI.md` ergänzt.
- **Das Gateway holt den Hostschluessel selbst** (`ssh_schluessel_lesen`,
  13.11., Entscheidung smilez): statt die Zeile aus `ssh-keyscan` einzutippen,
  startet das Gateway das Programm als **Kindprozess mit fester `argv`**
  (`-T 5 -p <port> -t ssh-ed25519,ecdsa-sha2-nistp256,ssh-rsa <adresse>`,
  keine Shell) und bricht nach 15 s hart ab — kein eigener SSH-Code, KEX und
  Signatur macht die geprueftes OpenSSH-Implementierung. Der Abruf
  **schreibt nichts**: er liefert Typ, Blob, gerechneten Fingerabdruck und
  einen Befund (`neu` / `unveraendert` / `geaendert`); in die Tabelle kommt
  der Schluessel erst durch `setzen`, also durch den Nutzer. Ein **geaenderter**
  Schluessel wird mit beiden Fingerabdruecken gemeldet und nicht uebernommen;
  eine Antwort fuer ein anderes Ziel (`[adresse]:port` bei Port != 22) bricht
  mit Grund ab; je Abruf eine Zeile in `state/log/ssh.log`, auch beim Erfolg.
  Im Modul „Fernzugriff" ein Knopf **Hostschluessel holen** mit Bestaetigung
  (bei „geaendert" rot: „Trotzdem uebernehmen"), die Zeile von Hand bleibt als
  Rueckweg. Op im Verteiler, Route `/api/ssh/schluessel`. Tests: cargo 394
  (7 neue: feste argv, Deutung mit Kommentaren, ed25519-Vorliebe, fremdes
  Ziel, leer ist ein Befund, drei Vergleichsfaelle, nichts geschrieben) und
  ein Web-Test fuer die Route; `rust/gegenprobe-ssh.sh` auf **27 Mutationen**
  erweitert (4 neue, alle rot).
  **Am Gerät belegt** (`chimera-pi`, Stand `da78746`): `ssh-keyscan` ist da
  (`openssh-client 1:10.0p1`), der Abruf eines echten Hosts (die eigene
  `localhost`) lieferte Typ, Blob und gerechneten Fingerabdruck, nach dem
  Bestätigen meldete derselbe Abruf „unveraendert“. Fuer den dritten Fall
  stand in der Tabelle bewusst der ECDSA-Schluessel: der Abruf meldete
  **„geaendert“** mit beiden Fingerabdruecken und die Datei blieb
  unberuehrt (md5 vorher = nachher). Protokoll: zwei Zeilen in
  `state/log/ssh.log`, eine je Abruf.
- **Der Ton erinnert an offene Freigaben** (13.11., Entscheidung smilez;
  dritte Stufe von „kein Ablauf mehr“): `src/chimera/freigabe_erinnerung.py`
  fragt über `op: freigabe_lesen` nach offenen Freigaben und spielt alle
  `erinnern_alle` Sekunden (mindestens 60, **Vorgabe 0 = aus**) einen kurzen
  Ton —
  **wiederholt, bis die Freigabe geschlossen ist**, auch wenn niemand da ist.
  Erster Ton erst **nach** dem Abstand (wer gerade freigegeben hat, soll nicht
  im selben Moment einen Ton bekommen); nach einer Pause klingelt es einmal,
  nicht nachgeholt. Ein Ton für alle fälligen Werkzeuge, nicht je Werkzeug
  einer. Kein `numpy` (Regel 5g): die Welle entsteht in `array`, gespielt
  wird mit `aplay -q -D <gerät> <datei>` und fester `argv`; ein Fehler wird
  gemeldet, nicht geworfen. Eingehängt in die bestehende Dienstschleife
  (`__main__.dienst`, 30-s-Takt) statt in einen zweiten Faden.
  `tests/test_freigabe_erinnerung.py` (38 Punkte, u. a. der Dienst ruft
  `erinnere` wirklich im Takt — „gebaut ist erst, wenn verdrahtet ist“),
  Gegenprobe `tests/gegenprobe_freigabe_erinnerung.py` (6 Mutationen).
- **Tailnet-Zustand auf der Statusseite — gelesen, nicht gesteuert** (13.11.):
  `rust/crates/tor/src/tailscale.rs` liest die **LocalAPI** von `tailscaled`
  (`/var/run/tailscale/tailscaled.sock`, `GET /localapi/v0/status`) und macht
  daraus eine Zeile in der Gruppe „Netz“: Zustand, eigener Name, erste eigene
  Adresse, „x/y Peers online“. Ausschließlich `GET` — die LocalAPI kann auch
  ändern, das Gateway nicht. **Opt-in:** fehlt der Socket, steht dort
  „nicht eingerichtet (tailscaled läuft hier nicht)“ und nichts bricht; der
  Pfad ist über `CHIMERA_TAILSCALE_SOCKET` überschreibbar. Dazu die Op
  `tailscale` am Gateway (dieselben Felder als JSON) und die DESIGN-Regel
  „Tailscale — gelesen, nicht gesteuert“. Vier Tests, darunter ein
  `Transfer-Encoding: chunked`-Fall (die LocalAPI liefert so) und der
  Opt-out-Fall; durchgespielt gegen eine LocalAPI-Attrappe im Sandkasten
  (`eingerichtet: true`, 2 von 3 Peers online).
- **Rechte je Host an `sshd(8)` nachgeprüft** (12.11.): **Vorgabe `zaun` =
  `restrict`** — ein Wort in derselben `authorized_keys`-Zeile, kostet auf dem
  Ziel nichts und schaltet PTY, Weiterleitungen und `~/.ssh/rc` ab;
  `force` = `restrict,command="<zaun>"` ist die freiwillig engste Stufe und
  die einzige, die eine Datei auf dem Ziel verlangt; `voll` = keine Optionen
  (das Verhalten von `ssh-copy-id`).
  **`rbash` heißt jetzt `zaun` und wird abgelehnt**: eine eingeschränkte
  Shell lässt sich über Editoren, `less` oder `BASH_ENV` aushebeln — sie sieht
  nach Zaun aus und ist keiner. `restrict` schaltet laut Doku alle
  Beschränkungen ein (auch künftige), statt sie einzeln aufzuzählen.
- **Die Wahl ist überall schaltbar — GUI und Kommandozeile** (DESIGN 5h):
  Neues eingebautes Web-Modul `wahl` (`web/module/wahl/`, Rechte
  `wahl-lesen`/`wahl-schreiben`) zeigt Teilstücke, Modellkette und
  Suchquellen und schaltet den Strom über `POST /api/wahl/strom`. Die
  Kommandozeile bekommt `chimera-tor --wahl [PFAD]` und
  `chimera-tor --wahl-stream an/aus [PFAD]`. **Eine Stelle für „ein Feld
  setzen":** `daten::wahl_feld_setzen` prüft Feldnamen (`stream`, sonst
  `feld_unbekannt`) und Typ (`true`/`false`, sonst `wert_ungueltig`), liest
  die Datei und erhält alle anderen Felder; `wahl.rs` ist die dünne Hülle für
  Telegram und Web, damit keine Tür ihre eigene Fassung von „lesen, ändern,
  schreiben" hat. Eine kaputte `wahl.json` wird gemeldet (`wahl_kaputt`,
  HTTP 409) und **nicht** überschrieben. Tests: 5 in `wahl` (Statustest,
  Erhalt der Kette, fremdes Feld, falscher Typ, kaputte Datei) und 5 in
  `web::tests` (Anzeigen, Speichern, Typ, Recht/Methode, Konflikt).
  Gegenprobe `rust/gegenprobe-wahl.sh`: 4 Verfälschungen, alle rot; die erste
  Fassung der Gegenprobe war wertlos (Filter `wahl::` traf die Web-Tests
  nicht) — das fiel beim Fahren auf, nicht beim Lesen.
  Am Gateway geprüft (`--dienst --socket` mit eigenen Pfaden):
  `--wahl` → `stream:false`, `--wahl-stream an` → Datei `stream: true`,
  Kette unberührt, `--wahl-stream vielleicht` → rc 2.
- **Die Kette lässt sich sortieren und kürzen** (12.11., DESIGN 5h): Im
  Modul `wahl` hat jeder Eintrag ▲/▼/✕; gesendet wird immer die **ganze**
  Liste an `POST /api/wahl/reihenfolge` — keine Teilzustände, keine zweite
  Prüfung. `daten::feld_wert_pruefen` ist aus `wahl_feld_setzen`
  herausgezogen und prüft je Feld: `stream` muss `true`/`false` sein,
  `reihenfolge` eine Liste gültiger Verweise `<anbieter-id>/<modell>`, ohne
  Doppelte, höchstens 64 Einträge; jeder Verstoß nennt den Eintrag
  (`wert_ungueltig`) und schreibt nichts. Die Web-Tür meldet eine kaputte
  Datei weiterhin als 409, eine abgelehnte Eingabe als 400. Tests: 2 in
  `wahl` (sortieren/kürzen, Schrott und Doppelte), 2 in `web::tests`
  (Oberfläche sortiert, kein Schrott in der Datei); Gegenprobe
  `rust/gegenprobe-wahl.sh` jetzt mit **7** Verfälschungen, alle rot
  (Verweis, Doppelte, rohe Liste kamen dazu).
- **Websuche, erste Stufe** (DESIGN Regel 5r): `op: web_suche` im Gateway
  (`suche.rs`) und das Werkzeug `web_suche` im Agenten. Quellen in
  `wahl.json` unter `suche.quellen`, in Reihenfolge: `searxng:<adresse>`
  (eigene Instanz, `format=json`; ein 403 nennt `search.formats` als Grund)
  und `ollama` (`https://ollama.com/api/web_search`, `OLLAMA_API_KEY` aus
  der Umgebung des Gateways). Fällt eine Quelle aus, wird die nächste
  versucht; ohne Quelle kommt `keine_quelle` mit Beispiel, nie ein stiller
  Ausfall. Treffer: 5 (bis 10), 400 Zeichen Auszug, 8.000 gesamt, nichts
  auf Platte. Der Agent hat weiter kein Netz — er fragt über den Socket.
  Tests: 8 in `suche` (Quellen lesen, Kürzen, 403-Text, Ausfall der ersten
  Quelle, fehlender Schlüssel) und 6 in `test_agent` (Gateway wird gefragt,
  Antwort wird lesbar, „keine Quelle" wird genannt).
- **Suchquelle `ddg` (DuckDuckGo lite), kostenlos und ohne Schlüssel**
  (`suche.rs`): die Ziele stehen prozent-kodiert im `uddg=`-Parameter des
  Weiterleitungs-Links, Auszüge in `class='result-snippet'`. Bewusst
  **Opt-in** (5r): kein Vertrag, die Seite kann brechen. Liefert sie keine
  Treffer, ist das ein benannter Fehler statt eines leeren Erfolgs.
  2 Tests mit einem echten Seitenausschnitt (Ziele, Entitäten, Kürzung,
  Bot-Seite ohne Treffer) und einer für `%XX`/`+`.
  **Am chimera-pi belegt (`dc9b8c2`):** `suche.quellen: ["ddg"]` in
  `wahl.json`, dann `op: web_suche` → drei deutsche Treffer (Wikipedia,
  Hostinger, Centron), und ein Auftrag an den Agenten („Suche im Netz …")
  kam mit zwei Treffern samt URL zurück — der Weg Agent → Gateway → Netz
  ist damit durchgängig belegt, ohne dass der Dienst selbst ins Netz geht.
- **Werkzeugschemas gehen nur an Modelle, die sie können** (DESIGN, Regel
  „Aufrufe, nicht Text“): Steht im Katalog `tools: false`, schickt das Gateway
  keine `tools` mit und sagt das in der Antwort
  (`werkzeuge_abgeschaltet`). `tools: null` (nicht gemessen) gilt nicht als
  „nein“ — da gehen sie raus wie bisher. Test: beide Fälle samt
  Anfragekörper.
- **`stream` ist umschaltbar** (DESIGN, Regel „Aufrufe, nicht Text“): Das
  Gateway liest `stream` aus `wahl.json` (Vorgabe **aus**) und setzt den Wert
  ausdrücklich — Ollama hat sonst `true`. Ist er an, werden die NDJSON-
  Teilstücke zusammengesetzt (`ollama::strom_sammeln`: Text anhängen,
  Werkzeugaufrufe je `index` zusammenführen, Argumente aus Objekt **oder**
  Text, Fehlerzeile wird nicht als Antwort verkauft), und das Ergebnis geht
  durch dieselbe Auswertung wie eine Antwort ohne Strom. In Telegram schaltet
  `/stream an` bzw. `/stream aus`; `/stream` allein zeigt den Zustand.
  Tests: 2 in `ollama` (Strom mit Aufruf über zwei Zeilen, Fehlerzeile),
  1 in `dienst` (Schalter wirkt, Teilstücke kommen als ein Text an),
  1 in `telegram` (Befehl mit und ohne Wert).
- **Die Reihenfolge aus `wahl.json` gilt vor der Serverreihenfolge**
  (`daten::bevorzugt`, `ollama::modell_waehlen`): Was der Nutzer vorn hat,
  wird genommen — aber nur, wenn der Server das Modell noch meldet und die
  Messung ihm nicht die Werkzeuge abspricht. Ohne Datei bleibt es bei der
  Reihenfolge des Servers.
- **Das Modell kommt aus der Serverliste** (`rust/crates/tor/src/ollama.rs`,
  `dienst.rs`): `ollama::modell_waehlen` ist der eine Ort für die Regel —
  ein genanntes Modell gilt; sonst das **erste in der Reihenfolge des
  Servers**, das der Katalog mit `tools: true` gemessen hat; sonst
  `kein_modell` mit Klartext-Grund („kein Modell", „keines kann
  Werkzeuge", „nicht gemessen"), und es wird nichts geschickt. `op: modelle`
  nennt dieselbe Wahl als `wahl` (und `wahl_grund`), damit der Dienst sie
  nicht nachbaut — er nimmt sie fürs Kontextfenster (5a). Ist für **kein**
  Modell etwas gemessen, misst das Gateway einmal selbst (12 s) und
  entscheidet neu; sonst bliebe ein Anbieter, den die Netzsuche nicht
  auffrischt (`auto: false`), dauerhaft ohne Antwort. Tests: 4 in
  `ollama`, 3 in `dienst` (u. a. „ohne taugliches Modell wird nichts
  geschickt" — der Testserver bekommt nur die Modellliste) und 5 in
  `tests/test_gateway_provider.py`. **Am chimera-pi belegt (11.11.):**
  `op: modelle` meldet `wahl: qwen3.6:27b` (erster Eintrag der Serverliste mit
  `tools`), und ein `op: chat` **ohne** Modellangabe antwortet mit genau
  diesem Modell — kalt 120,7 s, Text „bereit".
- **`tools/gateway-binary.sh`:** legt ein gebautes Binary ab und schreibt
  Prüfsumme und Stand dazu; prüft vorher, dass es läuft und die `VERSION`
  der Quelle nennt (`--ohne-probe` für fremde Architekturen, mit Warnung).
- **ACP-Transportschicht** (`rust/crates/acp/src/transport.rs`): Der Kern
  kennt nur einen `Strom` aus JSON-Zeilen; `Stdio` hängt ihn an stdin/stdout
  (der Fall, den eine IDE erwartet), weitere Transporte (Unix-Socket,
  HTTP/WebSocket) setzen dasselbe Merkmal um. `bedienen()` läuft bis zum
  Verbindungsende; eine kaputte Zeile beendet die Sitzung **nicht** — der
  Client bekommt `-32700` und die nächste Anfrage wird beantwortet. Meldungen
  eines Zuges gehen vor dessen Antwort raus, sonst sähe der Client die
  Aktualisierung erst nach dem Ende. Fünf Tests mit In-Memory-Strömen
  (drei Anfragen → drei Antworten plus Meldung, kaputte Zeile, leere Eingabe,
  Meldung ohne `id`, eine Ausgabezeile je Nachricht).
- **ACP-Kern** (`rust/crates/acp`, `chimera-acp`): JSON-RPC 2.0 mit
  Zeilenrahmen und der Mindestumfang aus der Regel „ACP“ — `initialize`
  (Protokollversion 1, nur Fähigkeiten, die es gibt), `session/new`,
  `session/prompt` mit `stopReason`, `session/update` als Meldung,
  `session/cancel` als Meldung ohne Antwort. Unbekannte Methoden, kaputte
  Zeilen und fehlende Parameter werden zu Fehlerantworten mit dem Code, den
  JSON-RPC 2.0 dafür vorsieht (`id: null`, wenn die Anfrage selbst unlesbar
  war) — ein Client mit Tippfehler kann weiterreden. Der Zeilenrahmen kommt
  aus `gemein::zeile`, der Kern ist synchron und ohne Laufzeit; was ein Zug
  inhaltlich tut, hängt am Trait `Agent`. 17 Tests, dazu vier Grenzfälle
  (Meldung ohne `id`, `id: null` als echte Anfrage, Bildblock wird
  abgelehnt statt geschluckt, mehrere Textblöcke bleiben getrennt).
- **Mojo:** Neuer Bereich `netz` — TCP-Probe auf öffentliche Adressen; fehlt das Netz, startet Mojo das WLAN neu (`nmcli`/`wpa_cli`/`wpa_supplicant`/`ifup`). Gezielt abfragbar mit `--mojo --bereich netz`.
- **Prioritäts-Verwalter** (`chimera.arbiter`): löst auf, wer das
  Ausgabegerät bespielen darf. Quellen mit fester Basis-Priorität, ein
  Platz je Quelle, Auflösung in drei Stufen (Priorität → jüngster
  Zeitstempel → feste Quellenreihenfolge). Kurze Laufzeit plus
  Erneuerungsbedingung statt langer Laufzeit, damit kein Eintrag
  hängenbleibt, den jemand zu löschen vergisst.
- **Dokumentation:** `docs/research/ACP.md` klärt die drei Protokolle mit dem Kürzel ACP und liest den Agent Client Protocol samt Android Studio Rabbit 2; `docs/research/ACP-MCP.md` vergleicht ihn mit MCP; die Regel „ACP“ legt Chimera als Agent hinter einer eigenen Tür fest. Die Regel „MQTT“ legt einen Broker in Rust fest, der gespeicherte Moods auf dem Display auslöst; PaKaChi-SM ist das Vorbild.
- **Ton:** Overlays werden zur Laufzeit geladen (`python3 -m chimera.displays
  ton whisplay`); die Bootkonfiguration bleibt neutral, damit dieselbe
  Karte auch in GamePi13 und E-Paper-Geräten startet.
- **Boot:** `chimera-hardware.service` erkennt bei jedem Start die Anzeige,
  lädt den Ton und übergibt beides an den Dienst — nach einem Kartentausch
  startet das Gerät ohne Installerlauf richtig (`chimera-install --hardware`).
- **GitHub Actions** (`.github/workflows/tests.yml`): Python-Tests auf 3.11
  und 3.13, Installer-Tests unter **dash und BusyBox** (beide unterscheiden
  sich von bash, aber nicht gleich), Syntaxprüfung aller Skripte, dazu ein
  Trockenlauf gegen ein erfundenes Wurzelverzeichnis — der prüft, dass der
  Installer im Trockenlauf wirklich nichts anfasst, auch keine Sicherung.
- **Modul 20 (`20-pakete.sh`) läuft vor allem anderen.** Es prüft und holt,
  was die späteren Module brauchen — und prüft danach, ob das Werkzeug
  wirklich *aufrufbar* ist, nicht nur ob apt Erfolg meldet. Anlass: Der
  erste echte Lauf scheiterte mitten in der Arbeit an fehlendem `make`.
- **Bestandsverzeichnis (`lib/bestand.sh`, `/var/lib/chimera/bestand.tsv`).**
  Jede Änderung am System wird mit Modul, Art und Pfad festgehalten —
  Grundlage für eine spätere Deinstallation. Entscheidend ist die
  Unterscheidung `neu` gegen `vorher_da`: `apt-get install` meldet Erfolg
  auch für bereits installierte Pakete, und was es vor Chimera gab, darf
  eine Deinstallation nicht entfernen.
- **Modul 30 (`30-headers.sh`) holt die Kernel-Headers** — eigenes Modul,
  weil das richtige Paket an Board *und* Kernelfassung hängt. Geprüft wird
  das Bauverzeichnis, nicht der Paketstatus: Ein Paket kann installiert
  sein und trotzdem zur falschen Kernelfassung gehören.
- **Netzzugriffe überleben Unterbrechungen (`lib/netz.sh`).** Ein Ausfall
  ist eine Pause, kein Ende: Downloads setzen fort (`curl -C -`), zwischen
  den Versuchen wird auf das Netz gewartet, und **jeder** Abbruch wird
  gemeldet. Ein stiller Wiederholungsversuch sieht von außen aus wie ein
  Hänger. Erreichbarkeit wird über TCP geprüft, nicht über ICMP; fehlt das
  Werkzeug dafür, heißt das „nicht prüfbar", nicht „nicht erreichbar".
- **Der Zusammenbau** (`chimera.app`, `python3 -m chimera`). Den gab es
  vorher nicht — der Agent wurde nirgends instanziiert. Setzt nichts
  voraus: ohne Anbieter, ohne Panel, ohne Skills läuft es und sagt, was
  fehlt.
- **LED-Taktfrequenz je Anzeige einstellbar** (`display.json` →
  `led_frequenz_hz`, Vorgabe 100 Hz, Whisplay 60 Hz). Drei Kanäle takten
  damit billiger: am Pi 9,6 % → **8,1 %** eines Kerns im Leerlauf. Am Gerät
  geprüft, dass 60 Hz nicht flimmern.
- **Tastenentprellung über den Pegel:** Die Taste prellt am Gerät bis 136 ms;
  Flankenketten wurden als mehrere Klicks gezählt (ein Druck ergab „dreifach").
  Jetzt weckt die Flanke nur den Faden, der auf 80 ms Ruhe wartet und dann den
  echten Pegel liest — gemeldet wird der Übergang, nicht die Flanke. Am Gerät
  belegt: fünf Gesten, je eine Protokollzeile.
- **Fünf Tastengesten** (`display/gesten.py`): kurz (<0,7 s), lang (0,7–2 s),
  halten (ab 2,0 s, während gehalten), `halten_ende` als Gegenstück (für
  Push-to-Talk), doppelt und dreifach im Klickfenster (0,8 s). Reine
  Zustandsmaschine nach Regel 7d; `GestenTakt` wartet auf die Frist und weckt
  sie. Der Druck quittiert sofort per LED, die erkannte Geste geht ins
  Protokoll. Test `test_gesten.py` 29 ok, Gegenprobe 8 ok.
- **Blinzeln hängt an der Uhr, nicht an der Bildzahl:** Abstand 3,0–8,7 s,
  Dauer 0,20–0,47 s (vorher 45–130 bzw. 3–7 Bilder, was nur bei 15 Bildern/s
  stimmte). Die Ruhe-Schleife schläft genau bis zum Blinzelbeginn, statt mit
  festem Vorlauf zu laufen — ein Vorlauf von 0,6 s kostete je Blinzeln fast
  eine Sekunde voller Rate (14,6 % statt 10,8 %).
- **Anzeige: Komponenten-Pipeline, Blink-Engine, Nachlauf-Effekte und
  Software-Dimming** kamen mit dem Renderer aus Noisy und laufen auf Zuständen
  statt auf einem Orchestrator; Muster sind reine Funktionen der Zeit
  (Regel 7d).
- **Ausdruck: Herkunft, Anlage- und Nutzungszeit** stehen an jedem
  Bibliothekseintrag; Einträge, die nur für einen Anlass gebaut wurden, werden
  nach dem Gebrauch wieder aufgeräumt.
- **uv für die Python-Abhängigkeiten in Modul 50** (`installer/lib/python.sh`).
  Vorgabe smilez (2.11./5.11.): uv löst Abhängigkeiten als Ganzes auf und ist
  auf dem Pi schneller als pip. Bauform:
  - uv liegt in einem **eigenen Werkzeug-venv** `<CHIMERA_OPT>/tools/uv` und
    wird **nur angelegt, wenn es fehlt**; installiert wird es mit pip (der
    die Prüfsummen der PyPI prüft).
  - `pydep_holen()` nimmt uv `pip install --python <venv>`; vorgeladene
    Wheels gehen als `--find-links` mit — **nur wenn das Verzeichnis
    existiert** (ein fehlendes bricht uv ab, gemessen).
  - **Harte Zeitgrenze** `CHIMERA_UV_FRIST` (Vorgabe 600 s) über `timeout`;
    fehlt `timeout`, läuft der Aufruf ohne Grenze.
  - **Rückfall auf pip** bei jedem uv-Fehlschlag — derselbe Abruf, dieselbe
    Warte-Schleife. Schalter `CHIMERA_UV=aus`.
  - Das Ergebnis zählt weiterhin: `pydep_ensure` misst nach dem Abruf, der
    Exitcode von uv oder pip entscheidet nichts.
  Tests `installer/tests/test-uv.sh` 20 ok (Werkzeug-venv, zweiter Aufruf
  richtet nichts mehr ein, venv nicht anlegbar → pip, uv scheitert → pip,
  uv **und** pip scheitern → Befund, Zeitgrenze greift in 1 s, `--find-links`
  nur bei vorhandenem Verzeichnis). Gegenproben: Zeitgrenze ausgebaut → 2 rot,
  Rückfall ausgebaut → 3 rot. `test-python-env.sh` 53 ok, `test-portability.sh`
  10 ok. **Am Pi gemessen (5.11., je eigener Cache, kalt, dieselben Pakete
  Pillow 13.0.0 + numpy 2.5.4): pip 41 s, uv 10 s.** uv liegt dort als
  0.13.7 (aarch64) unter `/opt/chimera/tools/uv`; der Lauf war grün, LED ok.
  Dabei fiel ein echter Fehler auf: Zuerst stand die Bereitstellung nur im
  Abrufzweig — auf einem Gerät, dessen Abhängigkeiten schon erfüllt sind,
  wurde uv also **nie** angelegt (Lauf grün, kein uv). Jetzt wird es auch im
  fertigen Fall bereitgestellt.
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
### Geändert
- **`chimera-acp.socket` steht wieder in der Klammer-Liste** (31.12.2026,
  `KLAMMER_SOCKETS` in `installer/lib/helfer.sh`). Der Installer hält den
  ACP-Socket jetzt wie die anderen Sockets an und startet ihn wieder — ein
  Editor, der während des Laufs verbindet, weckt sonst das Gateway, das die
  Klammer gerade angehalten hält. Am 24.12. stand er schon einmal darin und
  wurde zurückgenommen, weil die Gegenprobe M3 am geänderten Protokoll hing;
  `a823982` misst die Klammer-Übernahme jetzt am Protokoll („Offene Klammer aus
  dem Neustart uebernommen"). Belege: `installer/tests/test-klammer-lauf.sh`
  (17 ok, `stop`/`start chimera-acp.socket`), `counter-check-klammer.sh` 7/7
  rot — neue Mutation `acp-socket-nicht-in-klammer`.
- **ACP-Kern nach dem Test Compatibility Kit der Spezifikation geschärft**
  (30.12.2026). Erster Lauf von `acp-tck` v0.6.0 (v1-Suite) gegen
  `chimera-gateway --acp-stdio`: 6 FAIL, `conformant: false`. Behoben:
  (1) `session/new` liefert je Aufruf eine eigene `sessionId` (`acp-1`,
  `acp-2` …; ACP-SESSION-002, MANDATORY — vorher zweimal `acp`);
  (2) ein `resource_link`-Block im Prompt wird angenommen und als Zeile
  `resource_link: <name> <uri>` an den Agenten gereicht statt mit `-32602`
  abgelehnt (ACP-PROMPT-003, MANDATORY); (3) `session/new` ohne `cwd` ist
  `-32602` (ACP-ERROR-002); (4) eine Anfrage vor `initialize` ist `-32600`
  (ACP-ERROR-005, der Kern merkt sich `initialize`); (5) `initialize` nennt
  `agentInfo` mit `name` und `version` aus `VERSION` (ACP-INIT-004).
  Offen bleibt ACP-SESSION-004 (ADVISORY): Chimera verbindet sich nicht mit
  den MCP-Servern des Clients — es ist kein MCP-Client (DESIGN, Regel „ACP").
  Bericht: `docs/messungen/2026-12-30-acp-tck.md`; nachmachen:
  `tools/acp-tck-lauf.sh` (Attrappe `tests/acp_tck_attrappe.py` am
  `sitzung.sock`).
- **Doku-Abgleich: vier „Bekannte Einschränkungen" waren durch den Code
  überholt** (21.12.2026). Gestrichen bzw. berichtigt (jeweils mit
  Fundstelle): `Action.OFFLOAD` ist seit 19.12. gebaut (`loop._offload`);
  Werkzeugaufrufe laufen seit 15.11. nativ (`tool_calls`), der Textweg ist
  Rückfall mit Rüge; „überträgt immer das ganze Bild" stimmt seit 03.11.
  (`3b4f824`, `aenderungsrechtecke`) nicht mehr; die Temperatur wird
  gemessen (`thermal_path`, `cpu_temp`, `hitze_takt`), nur die Drosselung
  der Zeichenlast fehlt. ROADMAP-Bullet „Teilübertragung des unteren
  Rands" entfernt; der Docstring von `statusline.zeichnen` sagt jetzt
  dasselbe. Ebenso entfernt: „Ambiente-Fenster und -Abstände einstellbar"
  — `FENSTER`, `FILLER_SEKUNDEN` und `SPERRE_JE_AUSDRUCK_S` sind seit
  03./04.12.2026 Ablage-Felder mit Eingabe im Reiter Einstellungen
  (`filler_fenster`, `filler_sekunden`, `filler_sperre_minuten`), und
  `MIN_ABSTAND_S`/`CHANCE` gibt es im Code nicht mehr.
- **Das LTSC-Wörterbuch (Befehl `/compact`) überlebt jetzt einen
  Neustart** (20.12.2026). Es lag nur im `Agent`-Objekt; nach einem
  Dienst-Neustart war es weg, bis `/compact` erneut lief. Jetzt schreibt
  `verdichten_jetzt` die Tabelle atomar nach
  `sitzungen/<id>/woerterbuch.json` neben `verlauf.jsonl` (Ablage:
  `woerterbuch_lesen`/`woerterbuch_schreiben`), und beim Start
  (`app.py`), beim Sitzungswechsel (`Session.wechseln`) wird sie gelesen;
  eine neue Sitzung beginnt mit leerer Tabelle (`neu`/`archivieren` setzen
  sie auf `[]`). Eine kaputte Datei gilt als „kein Wörterbuch" — die
  Kompression ist Beiwerk. Belege: `tests/test_agent.py` 250 ok (neu:
  Wörterbuch liegt in der Sitzung, überlebt Neustart, danach wieder aktiv),
  `tests/gegenprobe_kontextvoll.py` **4/4 rot** (Speichern entfernt → rot).
- **Die Prompt-Eingabe im Web-Chat hat jetzt Listenfortsetzung und eine
  Prompt-Historie** (20.12.2026, smilez: *„das prompt Eingabefeld … soll
  funktionieren wie Obsidian / Claude"*). `1. …`/`1) …` und `- …` am
  Zeilenanfang bekommen mit Enter die nächste Markierung (`2. …`), auf einer
  leeren Listenzeile beendet Enter die Liste (Markierung fällt weg, Nachricht
  geht ab). Pfeil hoch/runter am Rand des Textes blättert durch die letzten
  50 gesendeten Prompts (im Browser gemerkt); mitten im Text bleiben die
  Pfeile, was sie sind. Belege: `tests/js/chat_eingabe.mjs` **44 ok**
  (17 neue Fälle an `listenFolge`/`historieSchritt`), `chat_eingabe`-Rahmen
  grün, Gegenprobe 2/2 rot.
- **Auf Ollamas Antwort wird ohne Zeitgrenze gewartet** (19.12.2026, smilez:
  *„Die Antwort die von ollama kommt, sowie die Zeit die es bis zur Antwort
  dauert braucht keine Grenze."*). Die 300-s-Grenze (`AUFRUF`) hat eine
  richtige Antwort abgeschnitten, weil qwen3.8:27b mit **17 Token/s** denkt
  (gemessen: 1.648 Token in 94 s; Kaltstart 68 s dazu). Der Chat-Aufruf läuft
  jetzt über `agent_ohne_grenze()` — die Verbindung hat weiter 5 s, das
  Warten auf die Antwort nicht. `AUFRUF` und der Grenze-Parameter in
  `fehler_bei_aufruf` sind weg; die Meldung nennt jetzt die Verbindung, nicht
  eine erfundene Antwortgrenze.
- **Ein CI-Lauf je Zweig — überholte Vollläufe werden abgebrochen** (13.12.2026,
  Befund und PR von pi500). Bis dahin lief jeder Push den vollen Lauf zu Ende,
  auch wenn zwei Minuten später der nächste Commit kam: **25 von 75
  Tests-Läufen** wurden während des Laufs überholt — **586 Job-Minuten** ohne
  lesbares Ergebnis (nachgezählt über die Läufe- und Jobs-API, 03.–13.12.);
  `concurrency` fehlte in **allen** Workflows. Jetzt `concurrency: group:
  tests-${{ github.ref }}, cancel-in-progress: true` in `tests.yml` (`edac481`)
  und `group: rust-${{ github.ref }}` in `rust.yml` (`2452292`). Abbrüche
  melden `conclusion: cancelled` — die Klingel der CI unterscheidet das seit
  1.0.39 von rot.
- **Der langsame Gegenproben-Job startet erst nach den billigen Jobs**
  (13.12.2026, pi500): `gegenproben-langsam` hängt jetzt an
  `needs: [python, typen, installer, trockenlauf]` (`1a9e1b8`). Gemessen an
  17 Tests-Fehlläufen: **428 Job-Minuten**, davon **330 in genau diesem Job**
  (er lief im Mittel 19 Minuten weiter, während `installer` nach einer Minute
  rot war). Grüne Läufe kosten unverändert dasselbe. Hinweis: Standard-Runner
  in öffentlichen Repos sind kostenlos — gespart werden Runner-Slots und
  Wanduhr, nicht Guthaben (Korrektur pi500).
- **Drei Dienste, drei Binaries — die Gewaltenteilung ist jetzt auch im
  Programm** (12.12.2026, smilez: *„Es müssen bei 3 Diensten auch 3 binarys
  sein … wenn Runner und keyvault im sohelper liegen, dann hat ein einzelnes
  binary sowohl die Schlüssel und darf auch ausführen — genau was wir mit der
  Triforce-Trennung vermeiden wollten"*). Bis heute starteten **beide** Units
  dasselbe Programm `chimera-sohelper` mit `--rolle run` bzw. `--rolle ssh`;
  der Schlüssel-Code lag also auch im Prozess, der Befehle ausführt, und
  `rolle_erlaubt()` hatte gar `_ => true` — eine unbekannte Rolle durfte
  **alles**.
  Jetzt: `chimera-gateway` (Netz, MCP/ACP), `chimera-sohelper` (Schlüssel),
  `chimera-runner` (Ausführen) — je ein eigenes Binary aus derselben Crate,
  per **Feature-Gate** gebaut (`schlussel` / `laeufer`), die Rolle steckt im
  Programm statt in einem Schalter; `--rolle` wird abgewiesen, `_ => true` ist
  `_ => false`.
  **Beleg (gemessen an den Binaries):** `chimera-runner` enthält **0**
  Treffer für `known_hosts` (der Schlüssel-Code ist nicht kompiliert), dafür
  die Run-Ops; `chimera-sohelper` 3 Treffer `known_hosts` und **0** für
  `pausieren`. Zwei Ziele mit *einem* `path` reichten nicht — Cargo baut sie
  einmal und die Gates fallen still weg (gemessen: md5-gleich); deshalb hat
  `chimera-runner` eine eigene Einstiegsdatei.
- **`DESIGN.md` wird geradegezogen: verworfene Entwürfe wandern nach
  `docs/GESCHICHTE.md`** (12.12.2026, smilez: *„Bitte gerade ziehen!"*, nach
  einer Dokumentprüfung). Der erste Fall: die Ambiente-Regel trug ihren
  **alten Entwurf vom 15.11.** als Fließtext neben der geltenden Fassung
  (75 Zeilen). Er liegt jetzt in `GESCHICHTE.md` — mit dem Grund, warum er
  verworfen wurde und was von ihm weiter gilt — und `DESIGN.md` behält einen
  fünfzeiligen Verweis. Nichts gelöscht, nur getrennt: das Design ist
  Blaupause, die Geschichte ist Beleg.
  Dazu im Design die **Gewaltenteilung als Tabelle** (drei Dienste + Chimera,
  wer was darf und was nicht), am Gerät gemessen.
  Stand: `DESIGN.md` 8.497 → **8.449** Zeilen; die übrigen verworfenen
  Abschnitte folgen nach demselben Muster.
- **Zwei Widersprüche in den Dokumenten behoben** (12.12.2026, gefunden bei
  einer Dokumentprüfung). (1) `docs/ROADMAP.md` führte den „geordneten Neustart
  vor OOM" als **offen**, während `docs/DESIGN.md` ihn am 29.11.2026 nach
  Messung **verworfen** hatte — zwei Wahrheiten über denselben Punkt. Die
  Roadmap sagt es jetzt wie das Design, mit der Messung als Grund. (2) Der
  Ausführer hieß an einer Stelle `chimera-sohelper`, an einer anderen
  `chimera-run`: Es gibt **ein Binary** (`/opt/chimera/bin/chimera-sohelper`)
  und **zwei Units** (`chimera-runner` für Nutzer `chimera-run` = Ausführen,
  `chimera-sohelper` für Nutzer `chimera-sohelper` = Schlüssel). Das steht
  jetzt einmal im Design, statt sich zu widersprechen.
  Gemessen dazu: `chimera` läuft in Python, `chimera-gateway`/`chimera-runner`/
  `chimera-sohelper` sind dasselbe Rust-Binary in drei Units — nicht vier
  Rust-Dienste.
- **Arbeitszustände stehen 3 s statt 1,5 s** (12.12.2026, Entscheidung smilez:
  *„Haltezeit 3 s"*). Anlass: ein Werkzeugaufruf dauert **0,01 s**, die
  Modellantwort danach ~75 s (qwen 35B auf einer RTX 3090) — mit 1,5 s waren
  die Zustände `WORK`/`TOOLS` rund 2 % der Turn-Zeit und praktisch unsichtbar.
  Nur die beiden Arbeitszustände bekommen die längere Frist
  (`MOOD_MIN_S_ARBEIT`), alles andere bleibt bei `MOOD_MIN_S` — sonst hinge das
  Gesicht generally 3 s hinter der Wirklichkeit.
  Beleg: `test_gesicht_haltezeit` **48 ok**, Gegenprobe von Hand (Frist auf
  1,5 s zurück → 2 Zusagen rot, Quelle per `cmp` zurück).
- **Der Loop bricht eine Rechte-Schleife ab, statt 30 Runden zu verbrennen**
  (12.12.2026). Am Gerät gemessen: ein Turn lief von Runde 14 bis 30, jede
  Runde ein `ls`/`find` auf einen Pfad, den der Ausführer nicht lesen darf —
  je ~75 s Modellzeit für nichts. Neu: `RECHT_HINWEIS_AB = 3` (das Modell
  bekommt einen Hinweis mit dem richtigen Weg: `list_dir`/`read_file`) und
  `RECHT_ENDE_AB = 5` (der Lauf endet mit **benanntem** Grund — welches
  Werkzeug, wie oft, und dass es einen anderen Weg braucht). Gezählt wird
  **in Folge und je Werkzeug**; ein gelungener Aufruf setzt zurück, damit
  echte Arbeit nicht bestraft wird, die einmal an eine geschützte Datei
  stößt.
  Beleg: `test_agent` **220 ok** (vorher 215), darunter die Wirkung im echten
  Lauf (genau 5 Aufrufe, Hinweis im Verlauf, Abbruchtext). Gegenprobe von
  Hand: Ende-Bedingung abgeschaltet → 3 Zusagen rot (u. a. „erwartet 5, bekam
  30"), Quelle per `cmp` zurückgelegt.
- **Ein Zustand, den niemand sieht, ist keine Anzeige: Mindeststandzeit für
  Systemzustände** (12.12.2026). Im Protokoll des laufenden Dienstes lebte
  `arbeitet` **27–66 ms**, dann setzte der Rundenanfang `denkt` — bei 0,45 s
  Überblendung unsichtbar, das Gesicht war faktisch immer „denkt". Die
  Mindeststandzeiten aus DESIGN 7a gelten nur für **vom Agenten gesetzte**
  Ausdrücke. Jetzt hält der Renderer den zuletzt gezeichneten Ausdruck
  `MOOD_MIN_S = 1,5 s`; der neue wird **verzögert, nicht verschluckt**.
  Ausgenommen bleiben Reflexe (`CHAOS`, `SCARED`, `SAD`, `SPEICHER`) und
  Sprechen/Hören — dort wäre eine Verzögerung eine falsche Aussage.
  Dazu: der neue Zustand `werkzeug` steht in `ZUSTAENDE`, sonst meldet die
  Statuszeile ihn nicht und springt auf den Grundzustand zurück.
  Beleg: `test_gesicht_haltezeit` **45 ok** (vorher 39), Gegenprobe von Hand
  (Haltedauer entfernt → rot, Quelle per `cmp` zurück), Nachbartests grün.
- **Der Ausführer sieht das Zuhause des Agenten — und nur dessen drei Bäume**
  (12.12.2026, Feststellung smilez: *„der eigene skills Ordner sollte ja wohl
  lese, schreib und änderungsrechte haben, genau so wie der eigene
  Arbeitsordner"*). Der Agent hatte seinen selbst geschriebenen Skill mit
  `ls`/`find` gesucht und „Keine Berechtigung" bekommen (Runde 14–30, je ~75 s
  Modellzeit für nichts). Jetzt: `chimera-run` in der Gruppe `chimera`,
  Durchgangsrecht (0710) auf `/home/chimera`, `/home/chimera/chimera` und
  `data`, 0770 + setgid auf `arbeit`, `gedaechtnis`, `skills`; neue Dateien
  erben über `Umask=0007` der Unit die Gruppe. **Die inneren Türen sind dabei
  zugemacht worden:** `config`, `einstellungen` und `sitzungen-ablage` standen
  auf 0755 und wären mit dem Durchgangsrecht lesbar geworden — sie gehören dem
  Dienst, nicht dem Agenten, und sind jetzt 0700.
  Alles im Installer (`sohelper.sh: runner_zugang`), nicht von Hand.
  Am Pi gemessen: `chimera-run` liest und schreibt in `skills/`, kommt an
  `sitzungen-ablage` und `config` nicht heran.
- **Dateiarbeit und Werkzeugarbeit sind zwei Zustände** (12.12.2026,
  Bestellung smilez: *„Work (Keyboard) und tool_use (Presslufthammer) sollten
  unterschiedliche Zustände sein … Work ist Dateien lesen, Dateien bearbeiten,
  Ordner erstellen … Tool_use sind skills, mcp, acp"*). Bisher meldete jeder
  Werkzeugaufruf `arbeitet`, und das Presslufthammer-Gesicht `TOOLS`
  (`ear_muffs` + `jackhammer`) benutzte **kein** Zustand — gemessen im
  Protokoll des laufenden Dienstes. Jetzt: `read_file`/`write_file`/`list_dir`
  → `arbeitet` (WORK, Tastatur), alles andere → `werkzeug` (TOOLS, mit
  Rückfall WORK/CURIOUS). Die Zuordnung steht an **einer** Stelle
  (`loop.DATEI_WERKZEUGE`, `loop.zustand_fuer`) und wird an beiden
  Ausführungsstellen benutzt (`_run` und `_führe_aus`).
  Beleg: `test_gesicht_zustand` **52 ok** (vorher 42), darunter die Wirkung
  im echten Lauf (Dateiwerkzeug → „arbeitet", anderes → „werkzeug") und
  `test_agent` 215 ok. Gegenprobe von Hand: `zustand_fuer` auf „arbeitet"
  festgenagelt → 5 Zusagen rot, Quelle danach per `cmp` zurückgelegt.
  Die Mindeststandzeit kam am selben Tag dazu (`MOOD_MIN_S` 1,5 s; für
  `WORK`/`TOOLS` 3 s — Eintrag oben), damit `arbeitet` nicht nach 27–66 ms
  wieder verschwindet.
- **Der Prompt verlangt eine Messung, bevor der Agent einen Mangel behauptet**
  (12.12.2026, Faden aus der Übergabe; Freigabe smilez). `SELBST_TEMPLATE` hat
  dafür zwei Zeilen bekommen: „Einen Mangel behauptest du nur, was du selbst
  gemessen hast: CHANGELOG und Roadmap sind Absichten von damals, kein Zustand
  von jetzt." Anlass: der Agent hat einen Roadmap-Punkt als offenen Mangel
  vorgelesen, während smilez die Funktion auf dem Schirm hatte. Eine Stelle —
  wirkt überall; der Hinweis bleibt unter der Cache-Grenze (Regel 5q, 9 Zeilen).
  Beleg: `test_selbstbild` **40 ok** (vorher 39), neue Zusage „der Prompt
  verlangt eine Messung" mit eigener Gegenprobe.
- **Die Selbstauskunft misst jetzt den Ist-Zustand am Gerät** (11.12.2026,
  smilez: *„Selbstbild soll vor allem den echten Ist-Zustand auf dem Gerät
  messen und nicht Annahmen aufgrund von Textdateien tätigen … erst messen
  dann bauen, nie auf Annahmen, nur auf Fakten"*). Sie sagte, was laut
  CHANGELOG gebaut ist — also Text, nicht Zustand.
  Neu gemessen, ohne Datei-Ableitung: **Sockets** (`gateway.sock`,
  `sitzung.sock`, `sohelper.sock` — da/FEHLT), **Anzeige** (Byte und Alter des
  Bildes), **Speicher** (MiB frei aus `/proc/meminfo`), **Gedächtnis**
  (GRUNDLAGEN, Tagesnotizen), **ausgelieferter Stand** (Version und Alter von
  CHANGELOG/ROADMAP). Die CHANGELOG-Liste bleibt als Kontext, steht aber unter
  der Überschrift *„Absicht zum damaligen Stand, KEINE Messung"*, und der Text
  sagt ausdrücklich, welcher Teil gemessen ist.
  Belege: `tests/test_selbstbild.py` **32 ok** (neuer Abschnitt: Sockets,
  Anzeige, Speicher, Stand sind im Text; Speicher ist eine Zahl; Sockets werden
  als da/FEHLT benannt); `test_agent` 215 ok.
- **Eine Quelle für die Gestaltung: `basis.css`** (09.12.2026, smilez:
  *„meine Idee war da eine SSOT zu schaffen und wer abweichen will kann das tun,
  muss es aber mitbringen"*). Die Palette stand im Rahmen, die Module
  wiederholten dieselben Farben als Zahlen — eine Änderung war eine Suche in
  zwölf Dateien.
  Neu: `rust/crates/gateway/web/basis.css` mit Palette (`--bg`, `--fl`, `--rd`,
  `--tx`, `--ak`, `--gedimmt`, `--fehler`, Radius, Abstand), Grundformen
  (`.karte`, Felder, `button`/`.knopf` inkl. `still`/`gefahr`, `h3`/`h4`,
  `.klein`, `.fehler`) und der Basis-Typografie. Der Rahmen bindet sie per
  `<link href="/basis.css">` ein, jedes Modul im Shadow-Root ebenso — und
  **harte Farbwerte sind dort ersetzt** (`#1c1f28` → `var(--fl)` usw.).
  Abweichen bleibt möglich, aber sichtbar: Eine eigene Regel steht im Modul und
  überschreibt bewusst.
  Ausgeliefert wird sie vom Gateway unter **`/basis.css` ohne Anmeldung** (die
  Anmeldemaske braucht sie, Farben sind kein Geheimnis); die Datei gilt, sonst
  die einkompilierte Fassung. Der Installer legt sie nach
  `/opt/chimera/web/basis.css` (Prüfsumme im Manifest) — Änderung ohne
  Rust-Build.
  Belege: `cargo test -p chimera-gateway web::` grün, `test-gateway.sh`
  **148 ok** (Installer legt die Datei), `tests/js/chat_eingabe.mjs` 26 ok,
  `chat_sitzungen.mjs` 10 ok, `anzeige_bild.mjs` 15 ok.
- **Die Web-Module kommen jetzt aus dem Repo, nicht aus dem Binary**
  (09.12.2026, smilez: *„er muss einfach den Modulordner aus dem repo
  kopieren, dann muessen wir den Inhalt nicht jedes Mal im Installer einpflegen,
  sondern nur im repo in den modules Ordner schieben"*). Bis heute steckten
  `chat.js`, `anzeige.js` und die anderen als `include_str!` **im Binary** —
  jede Textänderung an der Oberfläche verlangte einen Rust-Build und ein neues
  Binary aus der CI.
  Neu: Der Installer legt `rust/crates/gateway/web/module/*` nach
  `/opt/chimera/web/module/` — jede Datei mit Prüfsumme im Manifest (also
  rückbaubar) und mit Prüfung des Ergebnisses, nicht des Exitcodes.
  **Was „idempotent" hier heisst** (smilez, 09.12.2026): Ein zweiter Lauf
  ändert nichts, wenn der Inhalt gleich ist; ist er **anders**, gilt der Stand
  aus dem Repo. Die Repo-Fassung ist die Wahrheit — **eine Anpassung am Gerät
  gehört nicht in diese Datei**, sondern in eine `*.conf` mit Variablen, die
  die Datei lädt (Muster der `woa-l`-Skills: Umgebung > conf > Vorgabe). Was
  keine Variable ist, ist Fachinhalt und kommt aus dem Repo.
  Damit das wirkt, ersetzt ein **vom Installer gelegtes** Modul das eingebaute.
  Die Unterscheidung kommt aus dem Manifest: nur was dort mit einem Pfad
  `/web/module/<name>/…` steht, gilt als vom Installer (root, aus dem Repo).
  Ein von Hand oder vom Agenten nachgelegtes Modul überschreibt weiterhin
  nichts — die Regel vom 04.12. bleibt.
  Belege: `cargo test -p chimera-gateway web::` **98 ok**, darunter zwei neue
  (`ein_vom_installer_gelegtes_modul_ersetzt_das_eingebaute`,
  `vom_installer` gegen ein Manifest mit und ohne Eintrag); der bestehende
  Test „ein nachgelegtes Modul überschreibt kein eingebautes" bleibt grün und
  setzt sein Manifest jetzt ausdrücklich auf eine leere Datei (die Tests
  laufen parallel).
- **Der Agent überdeckt den Zustand — begrenzt** (09.12.2026, smilez:
  *„Wenn er es im Turn setzt soll es denken/arbeiten/tooluse für 30 Sekunden
  überschreiben. Er darf eigene ausdrücke nur max 10 bis 60 Sekunden anzeigen,
  dann greift wieder das System"*). Zwei Fehler waren gleichzeitig im Code:
  Ohne `dauer` stand ein Ausdruck **bis zur Ablösung** (der Zustand des Systems
  war dauerhaft außer Kraft), und während eines Zustands wurde ein gesetzter
  Ausdruck nur **gemerkt** statt gezeigt (ein mühevoll gebautes Gesicht war nie
  zu sehen). Jetzt: ohne Angabe **30 s**, Grenzen **10–60 s**, ein Ausdruck mit
  eigener Länge (`BONG`) läuft ganz, und einer, der dem Zustand ohnehin
  entspricht, steht kurz (10 s) — er sagt nichts Neues. `spricht`/`hoert` und
  die harten Zustände bleiben unüberdeckbar (Mund bzw. Alarm). Der Idle-Filler
  folgt weiter `filler_sekunden`, nicht diesen Grenzen.
  Belege: `test_gesicht_haltezeit` **39 ok** (neue Fälle: 30-s-Vorgabe, `0` ist
  nicht endlos, Deckel 60, Modell kürzt eine Animation nicht, Sprechen bricht
  die Frist); Gegenprobe **9/9 rot**, davon neu `standzeit-abgeschafft`;
  `test_agent` 215 ok, `test_mood_ablage` 51 ok, `test_gesicht_zustand` 38 ok.
- **Der Anker-Prüfer sieht jetzt die ganze Wahrheit** (04.12.2026, Fortsetzung
  des Eintrags unter „Hinzugefügt"). Der erste Wurf las nur `mutiere`-Aufrufe
  — die Skripte nennen ihre Verfälschung aber auch `mut` (189×) und `mutation`
  (21×). Der Prüfer sah damit **rund zwei Drittel aller Verfälschungen nicht**
  und meldete trotzdem „0 Befunde"; aufgefallen ist es, als der Lauf von
  `gegenprobe-daten.sh` einen toten Anker fand, den er übersehen hatte.
  Dazu kamen fünf echte Formen, die der Parser erst lernen musste: sed-Muster
  (`s#alt#neu#`, inklusive `^` und `\|`), eine Zieldatei als erstes Argument,
  `$DATEI`-Variablen, Pfade relativ zu `src/`, `rust/` und
  `rust/crates/gateway/src/`.
  **Stand jetzt:** 346 Anker geprüft, 10 offene Befunde, 9 nicht eindeutig
  zuordenbar, 30 statisch nicht prüfbar (sed-Muster mit Regex-Bedeutung —
  als Lücke benannt statt als falscher Alarm gemeldet).
  Die 10 offenen Befunde stehen in `tools/gegenproben-befunde.txt` (Muster wie
  `tools/ty-befunde.txt`): der Wächter ist nur rot, wenn ein **neuer**
  dazukommt — sonst schaltet jemand die CI wegen eines Altbestands ab.
  Neu außerdem `tools/gegenproben_rust.sh`: lässt die Rust-Gegenproben
  nacheinander laufen und zieht eine Bilanz. Sie laufen **nie** in der CI
  (je 5–15 Minuten); heute liefen zum ersten Mal fünf davon: `web` 21 rot,
  `status` 15 rot, `vorlage` 10 rot, `daten` 10 rot — aber `daten` meldete
  dabei „MUSTER FEHLT: sidecar-nicht-ersetzt" und zählte das als grün.
  Belege: `tools/gegenproben_pruefen.py` 346 Anker / 0 neue Befunde;
  Gegenprobe des Wächters 4/4; `test_gegenproben_anker` grün.
- **Das Zuruf-Werkzeug `ruhezeit` setzt jetzt auch Sperre und Standzeit**
  (04.12.2026). Bisher nur die Ruhezeit vor der Idle-Animation; `filler_sperre`
  und `filler_sekunden` waren nur über den Reiter erreichbar. Jetzt ein Weg für
  alle vier Werte (`von`/`bis`, `sperre`, `sekunden`; ohne Angabe nennt es
  alles) — sie gehören zur selben Sache und liegen in derselben Ablage. Ein
  zweites Werkzeug hätte zwei Wege für eine Handlung ergeben.
  **Dabei fiel ein toter Prüfer auf:** der alte Anker der Gegenprobe
  (`ok2, meldung = rt.setzen("filler_ruhe_max_minuten", hi)`) traf nach dem
  Umbau nichts mehr, die Verfälschung „setzt nur die erste Grenze" lief ins
  Leere. Ersetzt und um zwei Verfälschungen ergänzt (Werkzeug ignoriert die
  Sperre; ohne Angabe nennt es nur die Ruhezeit).
  Belege: `test_ruhezeit` 33 ok (24 vorher), Gegenprobe 3/3 rot, `test_agent`
  215 ok. Nebenbei: vier Kommentare und eine DESIGN-Zeile schickten den Nutzer
  noch in den **Avatar-Reiter**, obwohl die Werte seit dem 15.11. im Reiter
  Einstellungen stehen.
- **Binary auf den Stand gebracht** (03.12.2026). `gateway/chimera-gateway-aarch64`
  samt `.sha256` und `.stand`: Prüfsumme `161c3287d55d…`, Stand `d69ed73`
  (vorher `0a50bfb` vom 1. Dezember). **Der Stand war zwei Stände in einem:**
  vierzehn Rust-Commits seit dem 1. Dezember — Modulfreigabe, iframe-Kapselung,
  CSP, Modul-Socket, Unit-Bau, ty-Fixes — waren gepusht, das Binary aber nicht
  nachgezogen. Wer gepullt und das Binary genommen hätte, hätte Code von heute
  mit einem Programm von vorgestern bekommen. Abgelegt mit
  `tools/binary-ablegen.sh` (Laufprobe: `chimera-gateway 0.1.0-pre`).
- **Begriff korrigiert: iframe-Kapselung, nicht „Sandbox"** (03.12.2026,
  Anmerkung smilez). Was ein Modul im Browser einsperrt, ist keine
  Betriebssystem-Sandbox — kein Namespace, kein `seccomp`, keine eigene
  Prozessgrenze, nur das `sandbox`-Attribut am `iframe`. Die System-Ebene ist
  Punkt 4 (eigener Prozess, eigener Nutzer). Im DESIGN klargestellt.
- **`counter-check-gateway` ist geteilt** (01.12.2026): ein Lauf von
  `test-gateway.sh` dauert 54 s, mit 33 Läufen kam die Gegenprobe auf über
  25 Minuten und fiel aus der CI (rc 124). Jetzt zwei Dateien —
  `counter-check-gateway` (19 Verfälschungen, **1051 s**) und
  `counter-check-gateway2` (13 Verfälschungen, **711 s**), beide grün
  (20 ok / 14 ok). Beide laufen im Job `gegenproben-langsam`, dessen Budget
  auf 130 Minuten steigt. Damit sind **alle 23** Installer-Gegenproben
  entweder im normalen Lauf (16) oder im langsamen Job (7) — keine bleibt
  ungeprüft.

- **Die „Zielwache" vor `git` ist wieder entfernt — sie war Zierde**
  (01.12.2026). Sie prüfte den gebauten Host gegen den erwarteten — und
  `format!` kann keinen fremden Host erzeugen, weil die Formprüfung nur
  `besitzer/name` durchlässt. Gemessen: Wache entfernt, alle Tests grün; der
  Versuch, sie über einen Parameter erreichbar zu machen, zeigte, dass sie
  **gegen sich selbst** prüft (tautologisch). Eine Zusage, die keine Eingabe
  erreichen kann, ist keine.
  **Stattdessen wird die Tür bewacht, die wirklich aus einer Einstellung
  kommt:** die API-Basis (`CHIMERA_GITHUB_API`) geht jetzt durch
  `ziel::basis_pruefen`. Ohne Schema wird das benannt, statt später als
  „nicht erreichbar" aufzutauchen. Beleg: `url_tests` (2), Gegenprobe
  gemessen (Prüfung entfernt → rot).

- **Tailnet sagt jetzt, was gemeint ist.** „Stopped · chimera-pi" las sich,
  als sei das *Gerät* gestoppt; gemeint ist das Tailnet, der Name ist nur der
  Knoten. Jetzt „Tailnet aus (Knoten chimera-pi)" bzw. „Tailnet an — Knoten
  …". Die Peer-Zahl erscheint **nur, solange das Tailnet läuft** (im
  ausgeschalteten Zustand meldet tailscaled die zuletzt gesehenen Peers), und
  nach dem Schalten wird bis zu 3 s gewartet, bis tailscaled den neuen
  Zustand meldet — statt eine halbe Sekunde den alten zu zeigen.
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
- **Der Kanalhinweis steht nicht mehr im Prompt** — `session.ask` gibt ihn
  getrennt mit (`kanal=`), `Channel.hint()` bleibt unverändert. Alte Verläufe
  mit `[Kanal: …]` im Text bleiben lesbar: `zerlegen()` blendet sie weiterhin
  aus, umgebaut wird nichts (Regel 8d).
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
- **Messreste gehören nicht nach `/tmp`** (13.11.): Am Pi lagen 276 MB alter
  Messbäume in `/tmp` — und `/tmp` ist dort eine tmpfs, also RAM. `free`
  meldete 309 MB „benutzt", während alle Prozesse zusammen 36 MB belegten
  (Gateway 1,8 MB, Ausführer 0,6 MB, Python-Dienst 48 MB). Geräumt; Messbäume
  und Zwischenstände gehören nach `/opt/chimera/logs/messungen/<thema>/`
  (Disk), nicht in eine tmpfs, die ein Neustart ohnehin leert. DESIGN,
  Regel 10q.
- **Drei Regeln nachgeschärft** (Review 11.11., nur Blaupause): Der
  Cache eines Laufs beantwortet nur die Frage, die gestellt wurde
  (`--bereich netz` hört nicht auf ein globales „ok"), eine Reparatur läuft
  zur Zeit (`state/mojo.lock`, nicht blockierend), `context_window` kommt aus
  der Serverabfrage statt aus einer Konstante, und atomares Schreiben heißt
  jetzt vollständig: eindeutiger Sidecar-Name je Schreiber, `fsync` vor dem
  Umbenennen, `copymode` für bestehende Rechte.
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
  eine Modulkonstante — auf dem Radxa heißt die Zone anders als auf dem Pi
  (Regel 10c).
- **`docs/DESIGN.md`, Abschnitt „Keine Secrets im Repo" verschärft und als Regel 13a gefasst:** Vor jedem Push läuft eine
  Prüfung auf Geheimnisse und Personenbezug, und sie belegt vorher, dass
  sie überhaupt etwas finden kann. Hinzugekommen in der Liste des
  Unerwünschten: private IP-Adressen, MAC-Adressen, Heimnetz-Hostnamen,
  private Mailadressen. Das Prüfwerkzeug selbst bleibt außerhalb des
  Repos — es nennt die Muster und damit die Form der geschützten Werte.
- **Installer: der abgekoppelte Helfer hat einen Laufzettel**
  (`/run/chimera-installhelper.status`). Die transiente Unit lässt sich über
  `systemctl` nicht abfragen („Failed to open /run/systemd/transient/…") und
  läuft trotzdem; der Zustand wird deshalb neben der Unit geführt, statt aus
  ihr gelesen.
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
### Entfernt
- **Tote Sicherung im Speicher-Modul** (01.12.2026). `backup_file` stand an
  genau einer Stelle (`installer/lib/speicher.sh`, zramswap) und war
  **unerreichbar**: dorthin kommt nur, wer keine Konfiguration hat — die
  Sicherung setzte `[ -f "$_sz_conf" ]` voraus. Bewiesen mit einem Lauf auf
  einem Feld **mit** vorhandener Konfiguration (Ausstieg „bereits
  eingerichtet", 0 Sicherungseinträge, Datei unverändert) und über die
  Bedingungskette (`speicher_zram_vorhanden` steigt bei vorhandener Datei aus).
  Der Rückbau hatte für dieses Modul also nie etwas zurückzuholen; die
  Verfälschung `rueckbau-ohne-sicherung` greift aus demselben Grund nicht und
  ist ebenfalls entfallen. Was Chimera **anlegt**, entfernt der Rückbau
  weiterhin (Regel 5e bleibt erfüllt).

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
- **ACP-Lesefaden: eine kaputte Zeile beendet die Verbindung nicht mehr**
  (29.12.2026). `bedienen_nebenlaeufig` kehrte bei `KeinObjekt` mit
  `Ende::Fehler` zurück — der synchrone Weg `bedienen` antwortet nach
  JSON-RPC 2.0 mit `-32700` (`id: null`) und macht weiter. Über stdio/socket
  ging der Client also mit leerer Ausgabe nach Hause, wo der Kern „mach
  weiter" verspricht. Jetzt geht der Parse-Fehler als `Arbeit::ParseFehler`
  durch dieselbe Reihe wie jede Anfrage (Reihenfolge bleibt wie beim
  synchronen Weg). Gefunden vom gemeinsamen Kern-Test
  (`kaputte_zeile_beendet_keinen_transport`, `gemeinsamer_kern_test_…`).
- **`session/update` geht mit JSON-RPC-Umschlag raus** (29.12.2026).
  `TorAgent` reichte die Aktualisierung als nacktes `{"sessionUpdate": …
  "content": …}` weiter — ohne `jsonrpc`, `method`, `params`, ohne
  `params.sessionId`. Ein Editor verwirft das; die ACP-Meldung ist
  `{"jsonrpc":"2.0","method":"session/update","params":{"sessionId":…,
  "update":{…}}}` (so schickte sie schon die Kern-Attrappe in
  `kern.rs`). Der zugehörige Unit-Test prüfte die nackte Form; er prüft jetzt
  Umschlag, `sessionId` und `params.update`. Gefunden vom gemeinsamen
  Kern-Test.
- **Dauer eines Werkzeugaufrufs ist nie 0 ms, wenn sie gemessen wurde**
  (21.12.2026). `int((jetzt-start)*1000)` schnitt einen sehr schnellen
  Aufruf (z. B. `list_dir` in der CI: unter 0,5 ms) auf 0 ab -- und 0 heisst
  in `Step.dauer_ms` „nicht gemessen". Jetzt `dauer_ms()` mit `max(1, …)`;
  der Test `test_agent` („nativ: Dauer gemessen") war daran in der CI rot
  geworden. Belege: `tests/test_chat_werkzeug.py` 25 ok („gemessene Dauer
  ist nie 0"), `tests/gegenprobe_chat_werkzeug.py` 3/3 rot.
- **Mojo-Reparatur-Sperre: ein technischer Fehler heißt jetzt „nicht prüfbar",
  nicht „belegt"** (21.12.2026). `ReparaturSperre::versuchen` machte mit
  `.ok()?` aus jedem Ordner-/Dateifehler ein `Belegt` — ein vorübergehender
  I/O-Fehler (oder ein falscher Pfad) sah aus wie „ein anderer repariert
  gerade". Jetzt gibt es `Sperre::Fehler(grund)` mit Klartext (Gateway meldet
  ihn und endet mit 75 wie bei `Belegt`), und der Test
  `nur_eine_reparatur_gleichzeitig` nennt beim Scheitern die Sperre, die er
  bekam. Belege: `cargo test -p chimera-gateway mojo::tests` 65 ok; Gegenprobe
  — Fehlerpfad wieder auf `Belegt` gelegt → `technischer_grund_wird_benannt_
  statt_belegt` rot. Anlass: der Test fiel am 21.12. einmal in einem Volllauf
  (Meldung nicht festgehalten, seither 9 Läufe grün).
- **Eine Zeitgrenze im Ollama-Strom heißt jetzt „Zeitgrenze", nicht „leere
  Antwort"** (19.12.2026). Im Gateway las `strom_sammeln` die Zeilen über
  `leser.lines().map_while(Result::ok)` — der erste Lesefehler beendete den
  Strom **stillschweigend**. Ein Abbruch nach `AUFRUF` (300 s) sah dadurch
  wie eine leere Antwort aus: gemessen 16:58:37 Runde 1 → 17:03:37 „Ollama
  lieferte eine leere Antwort." (genau 300 s). Jetzt `zeilen_sammeln()` mit
  Fehler, `ist_zeitgrenze()` erkennt `TimedOut` → Antwort `zeitgrenze` mit
  „nach 300 s nicht geantwortet (Zeitgrenze im Strom)". Beleg:
  `cargo test -p chimera-gateway ollama` **48 passed** (neu:
  `lesefehler_im_strom_wird_zeitgrenze_statt_leer`), Gateway-Binary neu gebaut
  und abgelegt.
- **Der Denktext kommt jetzt auch beim direkten Ollama-Anbieter an**
  (19.12.2026). `provider/ollama.py` las `message.thinking` nur im
  Fehlerzweig („nur gedacht"); `letzte_gedacht` setzte bis dahin nur der
  Gateway-Weg. Folge: in allen Sitzungen am Pi stand **0× `gedacht`** im
  Verlauf, obwohl das Modell ihn liefert (am Server nachgemessen: 188 Zeichen
  bei „Sag nur: hallo"). Jetzt `self.letzte_gedacht = message.thinking` in
  `call()`. Belege: `tests/test_provider.py` **48 ok** (neu: „Denktext kommt
  im Anbieter an", „ohne Denktext bleibt es leer"),
  `tests/gegenprobe_provider.py` (zwei Verfälschungen, beide rot an der
  erwarteten Stelle).
- **Der Runner antwortet im `ping` mit seinem eigenen Namen** (19.12.2026).
  `rust/crates/sohelper/src/main.rs` lieferte hart `"programm":
  "chimera-sohelper"` — auch `chimera-runner` (baut `main.rs` per `include!`
  mit). Jetzt `env!("CARGO_BIN_NAME")` wie bei `--version` und der Rolle; die
  Antwort steht in `ping_antwort()` und ist damit testbar. Beleg:
  `cargo test -p chimera-sohelper` **12 passed** (neu:
  `ping_nennt_das_eigene_programm`), beide Rollen-Binaries `cargo check` ok.
- **Ein 32-K-Fenster (Ollama) verdichtet jetzt, statt ins Volllaufen zu geraten**
  (17.12.2026). `Policy.for_window` gab für 32–64 K `compact_at = 0` („nur
  Auslagern", HERKUNFT 2.3) — und `Action.OFFLOAD` ist nicht gebaut: der Loop
  ließ es fallen. Auf dem 32.768er-Fenster von qwen3.8:27b wuchs der Verlauf
  auf **30.885 von 32.768 Prompt-Token** (237 Nachrichten), nichts griff, und
  das Modell antwortete leer (vier Fehlschläge im Web-Chat, 00:34–00:40).
  Jetzt: `compact_at = window - 10_000` (bei 32 K: 22 000), wie beim Auslagern.
  Die Verdichtung ist mechanisch: aus 190 Nachrichten wurden **1.777 Zeichen**.
  Dazu `estimate_tokens`: **3 statt 4 Zeichen je Token** — mit 4 schätzte sie
  21.327, wo Ollama 30.885 meldete (Faktor 1,45), die 95-%-Schwelle also nie
  erreicht. Belege: `tests/test_agent.py` **223 ok** (neu: „32-K-Fenster
  verdichtet bei Rest 10 K", „ab 22 K wird verdichtet", „knapp darunter noch
  ok"), `tests/gegenprobe_kontextschwellen.py` (compact_at zurück auf 0 →
  rot an der erwarteten Stelle). DESIGN-Abschnitt „Gestaffelte
  Kontextschwellen" nachgezogen; ROADMAP-Bullet entfernt.
- **Ollama-Fehler kommen jetzt an: aus „leere Antwort" wird der echte Text**
  (17.12.2026). Ollama antwortet auf einen kaputten Tool-Call-Parser mit
  **HTTP 200** und einem Dokument `{"error": "XML syntax error …"}` **ohne**
  `message`. `provider/ollama.py` las nur `data.message.content` und meldete
  „Ollama lieferte eine leere Antwort." — viermal an dem Abend im Web-Chat
  (00:36:01, 00:37:11, 00:37:52, 00:40:49, je ~30 s). Jetzt: `if data.get("error"):
  raise LLMError("Ollama: " + data["error"])`. Beleg: `tests/test_provider.py`
  (46 ok, neu: „error wird benannt", „nicht 'leere Antwort'") und
  `tests/gegenprobe_provider.py` (Verfälschung entfernt die Zeile → rot an der
  erwarteten Stelle).
- **Das Rust-Workflow war seit `25f68f0` durchgehend rot — sechs Stunden
  unbemerkt** (13.12.2026, gefunden beim Aufräumen der CI). Zwei Ursachen:
  (1) `rust.yml` rief cargo ohne `--features` auf, obwohl die beiden
  Dienste-Binaries seit `25f68f0` `required-features` tragen (`schlussel` /
  `laeufer`) — der Debug-Build brach ab, der **Release-Build hätte die
  Binaries still übersprungen**; (2) `let rolle = if cfg!(feature = …)` stand
  in `main.rs`, das `runner_main.rs` per `include!` einbindet — mit beiden
  Features im selben Aufruf meldeten **beide** Ziele die Rolle `ssh`, und der
  Runner verweigerte `run`. Jetzt entscheidet `env!("CARGO_BIN_NAME")`, und
  jedes Binary wird in einem **eigenen** Aufruf mit genau seinem Feature
  gebaut (ein gemeinsamer Aufruf baute `ssh.rs`, das an `schlussel` hängt,
  auch in den Runner). Belege: `tests/test_sohelper_gleichheit.py` **49 ok,
  0 fehlgeschlagen** (vorher 55 Fehlschläge), `chimera-runner --version` →
  `chimera-runner 0.1.0-pre`, beide Builds einzeln grün. Neu:
  `tests/test_rust_bauaufrufe.py` liest die Anforderung aus der `Cargo.toml`
  und schlägt an, wenn ein Bauaufruf im Repo das Feature weglässt
  (Gegenprobe: `--features` aus einer Workflow-Zeile entfernt → rot).
- **`gegenprobe_selbstbild` war rot, weil der Test eine Form verlangte statt
  einer Wirkung** (11.12.2026, CI-Lauf 48878726702). Mein neuer Messungs-Test
  verlangte die Zeile „Ausgelieferter Stand:" **immer** — die Gegenprobe fährt
  den Test aber in einer Kopie von `src/`, wo `wurzel()` keinen Quellbaum
  findet und der Text korrekt „Quellbaum: nicht gefunden — nicht raten" sagt.
  Die Zusage lautet jetzt: **Stand gemessen oder ausdrücklich als nicht messbar
  benannt** — beides ist ehrlich (Regel 8a).
  Belege: `gegenprobe_selbstbild` **7/7 rot**, Grundlauf grün;
  `test_selbstbild` 32 ok.
- **„Die Gebührenanzeige wurde nie im Browser gesehen" — Roadmap als Messung
  vorgelesen** (11.12.2026, smilez: *„eine lüge … die die roadmap oder der
  changelog sie haben glauben lassen"*). Der Roadmap-Punkt vom 15.11. sagte
  „nie im Browser angesehen"; der Agent trug das als **aktuellen Mangel** vor,
  während smilez die Anzeige auf dem Schirm hatte (DeepSeek 6,60 USD + 165,70
  CNY = 29,02 €, Ollama „kein Guthaben nötig", Kurs „1 CNY = 0,14 €").
  Zwei Korrekturen: (1) Der Roadmap-Punkt nennt jetzt den belegten Stand und
  lässt nur den noch fehlenden `node`-Test offen. (2) Die Selbstauskunft
  (`selbstbild.py`) hängt an die Offen-Liste einen **Warnhinweis**: das seien
  Absichten aus der Roadmap, keine Messung — *„behaupte keinen Mangel, den du
  nicht selbst gesehen hast."*
  Belege: `test_selbstbild` **26 ok**, Auskunftstext enthält den Hinweis.
- **Das Archiv war im Chat unsichtbar — nur die gepackten Einträge wurden
  gelistet** (09.12.2026, von smilez gemeldet: *„kann keinen Chat aus dem Archiv
  mehr laden oder darauf verweisen"*). Mit dem Umstieg auf entpackte Archive
  (die zehn jüngsten als Verzeichnis) sammelte `sitzungen()` weiter nur
  `*.tar.gz` ein — das Archiv kam leer beim Fenster an, obwohl zwei Chats darin
  lagen.
  Neu: `sitzungen()` liefert je Eintrag **Kennung, Titel und Zeit**, sortiert
  neueste zuerst — Verzeichnis *und* `.tgz`. Das Chat-Fenster zeigt daraus ein
  Dropdown mit **„Titel — Datum Uhrzeit (Archiv)"** (smilez: *„Archiv sollte ein
  dropdown menü mit Chat Titel und timestamp sein"*); ältere Dienste, die nur
  Kennungen liefern, werden weiter gelesen.
  Belege: `tests/test_sitzungen_themen.py` **22 ok** (drei neue Zusagen:
  Archiv gelistet, je Eintrag Kennung/Titel/Zeit, nach Zeit sortiert);
  `node --check` der `chat.js` sauber.
- **Berechtigungsfehler in jedem Reiter: die Installer-Module galten als
  „nachgelegt"** (09.12.2026, von smilez gemeldet — *„Berechtigungsfehler IN
  JEDEM TAB!"*). Mein Umbau, der ein Modul aus dem Ordner das eingebaute
  ersetzen lässt, übernahm es mit `eingebaut: false` (so liest `manifest_lesen`
  es von der Platte). Folge: Das Modul hatte **keine Rechte** mehr — „kein Modul
  hat das Recht 'anbieter-lesen'" in jedem Reiter, ungestylte Formulare, und der
  Chat-Knopf ohne Wirkung.
  Neu: Ein Modul, das der Installer aus dem Repo gelegt hat, **ist** das
  eingebaute Modul — es wird mit `eingebaut = true` übernommen, damit seine
  Rechte und die gemeinsame Gestaltung erhalten bleiben. Es unterscheidet sich
  nur darin, woher der Text kommt (Datei statt `include_str!`).
  Beleg: `cargo test -p chimera-gateway web::` **99 ok**; der Test
  `ein_vom_installer_gelegtes_modul_ersetzt_das_eingebaute` prüft jetzt auch das
  Flag (`assert!(chat.eingebaut)`) — vorher sah er nur die Ersetzung und ließ
  den Rechteverlust durch.
  **Sofortmaßnahme am Pi:** die Moduldateien beiseitegelegt
  (`/opt/chimera/web/module.aus-2026-12-09`), bis das Binary mit dem Fix
  eingespielt ist; die eingebauten Module tragen wieder Rechte und Gestaltung.
- **Das Gateway lieferte weiter die einkompilierte Moduldatei — die Kopie des
  Installers war wirkungslos** (09.12.2026, am Pi gemessen). Die Datei im Ordner
  war **20 405 Byte**, ausgeliefert wurden **20 383** — also die Fassung aus dem
  Binary. Grund: `modul_datei` nahm **immer** `EINGEBAUT` zuerst; mein erster
  Fix (`module_erkennen`, Ordner-Modul ersetzt das eingebaute) hatte die zweite
  Stelle nicht erreicht. Zwei Orte, eine Regel — der Klassiker.
  Neu: `modul_datei` liest die Datei aus dem Ordner, **wenn** das Modul im
  Installer-Manifest steht (dieselbe Bedingung wie in `module_erkennen`); sonst
  bleibt es bei der einkompilierten. Der Datei-Typ kommt aus einer eigenen
  Funktion, und unbekannte Endungen werden weiterhin nicht ausgeliefert.
  Beleg: `cargo test -p chimera-gateway web::` **99 ok**, darunter
  `eine_geaenderte_datei_im_ordner_wird_ausgeliefert` (Ordner-Fassung gilt mit
  Manifest-Eintrag, einkompilierte ohne).
- **„counter-check-gateway2 bricht ab" — die Prüfbäume lagen im App-Cache**
  (09.12.2026, nachgesehen statt vermutet). Der Abbruch
  `can't create …: nonexistent directory` war kein Testfehler: `CHIMERA_TESTDIR`
  fiel auf `$TMPDIR`, und das ist auf dem Gerät der **App-Cache**
  (`/data/user/0/com.openminis.app/cache`) — von der App verwaltet und unter
  Platzdruck geleert, auch mitten im Lauf. Dazu kamen **parallele Läufe**
  (zwei gestartete Gegenproben, die einander die Verzeichnisse unter den Füßen
  wegzogen) und **Reste nach SIGKILL** (der Trap läuft dann nicht).
  Neu: Vorgabe **`/var/tmp`** statt `$TMPDIR` (dieselbe Regel wie in GLOBAL:
  Prüfbäume nicht nach `/tmp`), Reste eines abgebrochenen Laufs werden beim
  Start weggeräumt, aber nur wenn kein anderer Lauf aktiv ist.
  **Und der eigentliche Grund für die rote CI:** In der Mutation
  `modul-nicht-idempotent` war das `&&` der Ersetzung nicht maskiert — `&` heißt
  in sed „der ganze Treffer", die Zeile wurde zu `if false if [ -f … ] && if [ -f
  … ]`, die Mutation traf daneben. Jetzt `\&\&`.
  Belege: `counter-check-gateway2.sh` **16 ok, 0 fehlgeschlagen** (vorher
  Abbrüche und zwei rote Mutanten), keine Reste in `/var/tmp`;
  `test-gateway.sh` 148 ok.
- **Zwei Shell-Dateien waren nicht mehr reines ASCII** (09.12.2026, vom
  Portabilitätstest in der CI gefunden). `installer/lib/gateway.sh` bekam beim
  Einbau der Modulablage deutsche Anführungszeichen, `tools/gegenproben_rust.sh`
  trug sie seit seiner Entstehung. Der Installer läuft unter `dash` und in
  fremden Locales; ein Umlaut im Kommentar ist dort kein Kommentar mehr, sondern
  ein Befund. Beide bereinigt (`ae/oe/ue`, gerade Anführungszeichen).
  Beleg: `test-portability.sh` **10 ok, 0 fehlgeschlagen** (vorher `FEHL alle
  Shell-Dateien sind reines ASCII`), `test-gateway.sh` 148 ok.
- **Das `chimera-sohelper`-Binary im Repo war älter als die Umbenennung — der
  Befehlsausführer lief ins Leere** (05.12.2026, vom Chimera-Agenten gemeldet
  und am Pi nachgeprüft). Bei der Umbenennung `chimera-tor` → `chimera-gateway`
  (30.11.) wurde der Socket `/run/chimera/tor.sock` zu `gateway.sock`; der
  Quelltext sagt das seit `52a00a5` auch so. Das **abgelegte Binary** in
  `sohelper/` blieb aber vom **29.11. 20:22** (`d2ccb26`) und enthielt weiter
  `/run/chimera/tor.sock`.
  Folge am Pi: `chimera-runner` fragt vor jeder Freigabe das Gateway über
  diesen Pfad. Der Socket existiert nicht mehr, also antwortet der Runner
  „Abgelehnt: 'ls' ist nicht freigegeben: das Gateway ist nicht erreichbar
  (/run/chimera/tor.sock: No such file or directory)" — **`run_command` war
  seit dem 30.11. tot**, obwohl alle vier Dienste `active` waren und
  `gateway.sock` lag. Die Meldung schickt in zwei falsche Richtungen
  („Freigabe" und „Gateway gestorben"); der Agent hat sie entsprechend
  gedeutet: „das Gateway ist gestorben".
  Dazu ein zweiter Fehler am Gerät: der Runner lief seit 29.11. 07:45 mit
  einem **gelöschten** Abbild (`/proc/<pid>/exe → chimera-sohelper (deleted)`) —
  der Dienst war beim Ablegen des Binaries am 29.11. 20:29 nicht neu gestartet
  worden.
  Neu: Binary aus dem CI-Artefakt zu `222563d` (Prüfsumme `a8f940d001e2…`),
  abgelegt mit `tools/binary-ablegen.sh --art sohelper`, am Pi über
  `chimera-install --only 55`, Dienste neu gestartet.
  Beleg: `strings` am Binary nennt nur noch `gateway.sock` und
  `sohelper.sock`; **Probe am Socket** — `{"op":"run","command":"id"}` an
  `/run/chimera/runner.sock` → `{"ok":true,"text":"uid=982(chimera-run) …"}`.
  Rückweg gesichert: altes Binary unter `/var/tmp/sohelper-vor-fix`.
  **Lehre:** `binary-ablegen.sh` prüft, dass das Binary läuft und seine
  Version nennt — es prüft **nicht**, ob es zum Quelltext passt. Die
  GLOBAL-Regel „wer Rust ändert, legt das Binary im selben Zug ab" gilt je
  Binary: bei der Umbenennung wurde `gateway/` nachgezogen, `sohelper/` nicht.
- **Der Anker-Prüfer war blind für mehrfache Anker in derselben Datei**
  (05.12.2026, DESIGN-Regel **„Ein Anker muss eindeutig sein“**). Eine Gegenprobe ersetzt mit
  `s.replace(a, b, 1)` — die **erste** Fundstelle. Steht das Muster zweimal im
  Code, verfälscht sie womöglich die falsche Stelle, und der Test bleibt grün.
  `tools/gegenproben_pruefen.py` prüfte das im Python-Zweig, im **Shell**-Zweig
  zählte er nur, in wie vielen *Dateien* der Anker steht: zweimal in derselben
  Datei galt als eindeutig.
  Gefunden durch den Lauf von `gegenprobe-quota.sh`:
  `ausgeschaltet-gefragt` stand in `quota.rs` an **zwei** Stellen (622
  `guthaben_verlauf`, 680 `op_lesen`), die Ersetzung traf die erste, der Test
  prüft die zweite — „GRUEN (schlecht)". Anker mit der Folgezeile eindeutig
  gemacht.
  Neu: Mehrfachtreffer in einer Datei sind ein Befund `MEHRDEUTIG <n>x in
  <datei>`. Regel im DESIGN (9a, mit Anlass und Verweis auf den Vorgang) und
  im GLOBAL-Regelwerk („Anker muss genau einmal vorkommen").
  Belege: `tests/gegenprobe_gegenproben_anker.py` **5/5** mit dem neuen Stand,
  **4/5** mit dem alten — der einzige Unterschied ist der neue Fall
  „mehrdeutiger Shell-Anker" (alter Stand: `rc 0`, kein Befund).
- **Acht Anker der `mojo`-Gegenprobe trafen den heutigen Code nicht mehr**
  (05.12.2026). Der Lauf von `rust/gegenprobe-mojo.sh` meldete vorher
  **49 rot, 8 grün** — die acht grünen waren nicht bestanden, sondern tot:
  nach dem Umbau von `mojo.rs` fand das Muster seine Stelle nicht mehr und
  zählte als Erfolg. Neu gefasst an der **heutigen** Stelle, mit derselben
  Zusage: `oracle-aendert` (Variable heißt `befunde`, nicht `erste`),
  `nachpruefung-ignoriert` und `rueckgabewert-zaehlt` (die Zuweisung steht
  jetzt über zwei Zeilen), `schluessel-ohne-gegenstand` (der Schlüssel ist
  heute `versucht`, nicht `versuche.iter().any(...)`), `schwelle`
  (Schwere-Filter statt `if b.schwere < …`), `anlauf-gilt-als-behoben`
  (Einrückung 12 statt 8), `ausgesetzt-wartet` (heute `all(ausgesetzt)`
  statt `any(!ausgesetzt)`) und `stufe-2-aus` (heute `<= TIER_MAX` statt
  `> TIER_MAX`).
  **Beleg: Lauf 57 rot, 0 grün, 0 „MUSTER FEHLT".** `mojo.rs` selbst blieb
  unverändert (`git status` nur die Gegenprobe); Anker-Prüfer danach
  **2 Befunde** (nur noch `anbieter`, `deepseek`), Baseline nachgezogen.
- **Der Agent sieht den Zustand seines Gesichts** (05.12.2026, Auftrag
  smilez: *„er muss den Zustand des Gesichts sehen, ob in einem Spiegel oder
  im Display ist egal … er muss von den Spiegeln nicht mal wissen"*). Neues
  Werkzeug `gesicht`: nennt **Ausdruck** (`face.state.mood_name`), **Zustand**
  (`denkt`/`arbeitet`/`wartet`), ob ein Ausdruck mit Dauer **sperrt**, ob ein
  **Idle-Filler** läuft und welchen Ausdruck der Agent zuletzt selbst gesetzt
  hat — dazu das gezeichnete Bild (Maße, Format, Zähler) als `anzeige.png`
  im Arbeitsordner.
  Vorher kannte der Agent nur seinen **Wunsch** (`set_face`); was wirklich
  stand, konnte überlagert sein (Zustand, ablaufender Ausdruck, Filler) — er
  hätte ein Gesicht behauptet, das so nicht steht. Die Route
  `/api/anzeige/bild` war für ihn nicht nutzbar (`anzeige-lesen` ist ein
  Modulrecht), und `safe_path` nagelt seine Dateien auf `CHIMERA_HOME` fest;
  deshalb ein Werkzeug mit **festem Pfad und ohne Argumente** statt einer
  Ausnahme in der Pfadprüfung.
  **Kein Bild ins Modell** — die Anbieter bekommen Text; das PNG ist für den
  Menschen und für ein späteres bildfähiges Modell.
  **Am Pi belegt (05.12.2026, 13:58):** Stand `3e6a989` eingespielt
  (`git archive` → `chimera-install --only 50` → Neustart, Sicherung unter
  `/var/tmp/code-vor-3e6a989.tgz`); der Werkzeugkatalog des Dienstes nennt
  `gesicht`, und der Bildteil liest den echten Spiegel (240×280, Zähler
  **73 → 91 in 6 s**, PNG nach `/tmp/anzeige.png` geschrieben). Den
  Zustandsteil liefert nur der Dienst — ein Aufruf ohne Anzeige sagt das
  („keins angeschlossen") statt etwas zu erfinden.
  Belege: `tests/test_tools_anzeige.py` **7 ok**; Gegenprobe
  `tests/gegenprobe_tools_anzeige.py` **3/3 rot** (fehlende Datei als Erfolg,
  unvollständig als gültig, Zustand verschwiegen); `test_agent` 215 ok.
- **Ein Test der Speicherwacht kopierte `/run` und `/tmp` — und zwar in ein
  Ziel, das selbst in `/tmp` lag** (05.12.2026, gefunden durch einen hängenden
  `cargo test` über 15 Minuten). `tick()` hatte die Sicherungsquellen
  (`/run`, `/tmp`) fest eingebaut; der Test `unter_der_schwelle_wird_gesichert`
  legte sein Ziel unter `temp_dir()` — also **in eine der Quellen**. Der
  Kopierer läuft bis Tiefe 6 und kopiert dabei sein eigenes Ziel mit: auf
  diesem Gerät (2,3 GB in `/tmp`) wuchs der Baum unbegrenzt, der Test kam nie
  zum Ende. Auf dem Pi fiel es nie auf, weil `/tmp` dort leer ist.
  Neu: `tick()` nimmt die **Quellen als Parameter** (der Dienst übergibt
  `/run` und `/tmp`), und `sichern()` lehnt ein Ziel ab, das in einer Quelle
  liegt — mit benanntem Grund statt halb gefülltem Verzeichnis (Regel 8a).
  Der Test baut seinen eigenen Quellbaum und prüft, dass die eine Datei
  wirklich gesichert wurde (vorher prüfte er nur, dass ein *Bericht* kommt —
  eine stille Sicherung wäre grün durchgelaufen).
  Belege: `cargo test -p chimera-gateway speicherwacht` **18 ok in 0,08 s**
  (vorher 15 min und kein Ende); Gegenprobe `if false && ziel.starts_with(quelle)`
  → `ziel_im_quellbaum_wird_benannt_abgelehnt` **FAILED**, Datei per `cp`
  zurückgelegt.
- **Zehn tote Anker und acht Mehrfachtreffer in den Gegenproben — alle
  nachgezogen und belegt** (05.12.2026, Fortsetzung von „Der Anker-Prüfer war
  blind …"). Nach dem Anker-Prüfer liefen **alle 16 Rust-Gegenproben** zum
  ersten Mal vollständig: `web`, `status`, `vorlage`, `daten`, `mojo` (04.12.)
  und `abruf`, `chatwahl`, `denken`, `freigaben`, `netzsuche`, `quota`, `ssh`,
  `wahl`, `anbieter`, `deepseek` (05.12.) — **0 grün** nach dem Nachziehen.
  Gefunden und repariert, je mit Lauf belegt:
  `mojo` (acht Anker, 57 rot / 0 grün — Details im Eintrag unten), `quota:
  ausgeschaltet-gefragt` (Anker stand in `guthaben_verlauf` **und** `op_lesen`),
  `anbieter: typ-ungeprueft` (saß auf `ollama_adresse`, der Test läuft über den
  `chat`-Zweig — jetzt `Ok((typ, adr)) if typ == "ollama" => { chat_ollama(…)`),
  `deepseek: denktext-geht-nicht-zurueck` (Bedingung heißt heute
  `!gedacht.is_empty() || tool_calls.is_some()`), `telegram: toter-token-abgelegt`
  (sed-Muster auf den `Err`-Zweig griff nicht mehr; jetzt ersetzt die
  Verfälschung `api.ich()` durch ein festes `Ok` — Lauf **22 ok, 0
  fehlgeschlagen**).
  Dazu acht **Mehrfachtreffer** aus dem geschärften Prüfer: `mojo`
  `permission-neustart` (traf `MUSTER` statt `NEUSTART_HILFT`) und
  `muster-voll-als-ram` (Analysetabelle statt Ausgabetext), `ssh`
  `aufnahme-ohne-freigabe` (Textzeile „Die Aufnahme für …") und
  `keyscan-rsa-zuerst` (Rang statt Altvergleich), `wahl` `kette-roh`
  (`reihenfolge`, nicht `suche`) und `tuer-ohne-recht` (Block bis `match was {`),
  `anbieter` `recht-ungeprueft`/`methode-ungeprueft` (die Tür an der Folgezeile
  `let mut anfrage: Value = …` erkannt).
  **Belege:** `tools/gegenproben_rust.sh` je Skript `rc=0 / 0 gruen`;
  `tools/gegenproben_pruefen.py` **346 Anker / 0 Befunde**; Baseline
  `tools/gegenproben-befunde.txt` leer; `tests/gegenprobe_gegenproben_anker.py`
  5/5.
- **125 Changelog-Einträge waren verloren — wiederhergestellt** (05.12.2026,
  beim Nachziehen von ROADMAP und CHANGELOG bemerkt). Drei Commits hatten beim
  Einfügen neuer Einträge den halben Abschnitt überschrieben statt ergänzt:
  `d419f2a` (30.11., −1618 Zeilen, laut Nachricht nur „Kapsel entfernen"),
  `398f5fd` (01.12., −741) und `bb7da12` (01.12., −53). Der Changelog ging von
  3404 auf 1786 Zeilen zurück; ganze Themen verschwanden (Changelog-Wächter,
  Bestandsverzeichnis, Boot-Schritte, Hostschlüssel, Blink-Engine). Aufgefallen
  ist es an der ROADMAP: sie führte „Kanalhinweis im Verlauf" als *erledigt,
  siehe CHANGELOG* — dort stand der Eintrag nicht mehr.
  **Wiederhergestellt:** `tools/changelog_verlust.py` findet Commits mit
  Netto-Verlust, `tools/changelog_wiederherstellen.py` holt die Blöcke aus dem
  jeweiligen Vorgängerstand zurück (überspringt, was heute inhaltlich schon
  steht, und die absichtlich gestrichene Kapsel) und setzt sie ans Ende ihres
  Abschnitts — dort stehen die ältesten Einträge, die Reihenfolge bleibt
  chronologisch. 112 Blöcke zurück, 1156 Zeilen; **2 ok** in
  `tests/test_changelog.py` (Struktur und „ROADMAP ohne Haken").
  Zweiter Fund in derselben Zeile: `3c1b575` hatte beim Einfügen des
  Anker-Eintrags den Titel des vorigen Eintrags ohne Zeilenumbruch angehängt
  (er endet auf `automatisch**`, direkt danach beginnt der nächste Titel) —
  getrennt, und `tests/test_changelog.py` prüft das jetzt (Punkt 6).
  **Lehre:** Ein Werkzeug, das in eine Datei schreibt, prüft vorher, ob die
  Zielstelle genau einmal vorkommt und ob danach **noch da ist, was davor da
  war** (Zeilenbilanz vor/nach). Ein Test, der nur die Struktur prüft, sieht
  den Verlust von 125 Einträgen nicht.
- **Sechs Rust-Gegenproben lieferten immer „Erfolg"** (04.12.2026). Sie
  endeten mit einem `echo` als letztem Befehl — der Rückgabecode war damit
  **0, egal was passiert war**. `gegenprobe-daten.sh` meldete „== 1 gruen ==",
  also eine Verfälschung, die nichts verfälschte … und rc 0. Wer die Skripte
  maschinell ausführt (der neue Sammellauf `tools/gegenproben_rust.sh`), hielt
  das für grün. Betroffen: `daten`, `freigaben`, `wahl`, `mojo`, `anbieter`,
  `netzsuche`; ergänzt ist überall `[ "$gruen" -eq 0 ]` am Ende, mit einem
  Kommentar, warum.
  **Der Anlass war ein toter Anker:** `sidecar-nicht-ersetzt` zielte auf
  `let _ = fs::remove_file(&tmp);` plus einem Block, den es nicht mehr gibt —
  die Verfälschung lief ins Leere und zählte als grün. **Neu gefasst** am
  selben Abend: gelöscht wird die Seitendatei jetzt VOR dem Umbenennen, dann
  bleibt das Ziel alt. Beleg: `gegenprobe-daten.sh` meldet
  `sidecar-nicht-ersetzt` als **rot (gut)**, 10/10 Mutationen rot, 0 grün,
  rc 0 — und die Meldung „1 gruen" von vorher ist verschwunden.
  **Und der eigene Prüfer übersah genau diesen Anker:** er las den *Namen*
  (`sidecar-…`) als sed-Muster, weil er mit „s" beginnt, und machte daraus
  den Anker `decar-n`. Erst nach zwei Korrekturen (nur Argumente prüfen, nie
  den Namen) erschien der Befund.
  Belege: `tools/gegenproben_pruefen.py` 346 Anker / 0 neue Befunde;
  `tests/test_gegenproben_anker.py` grün; Syntax aller sechs Skripte geprüft.
- **Eine Verfälschung in `gegenprobe-status.sh` lief ins Leere**
  (04.12.2026). `"Speicher: frei statt belegt"` zielte auf
  `let belegt = gesamt - frei;` — die Zeile heißt seit dem Umbau auf
  `swap_mib` `let belegt = g.saturating_sub(f);`. Der Anker traf nichts mehr,
  die Zusage „belegt ist gesamt minus frei" war damit ungeprüft. Anker auf den
  heutigen Code gesetzt (`f` statt `frei` als Gegenprobe).
  **Und darunter lag ein zweiter Fehler:** der erste Lauf nach der Reparatur
  meldete 14 rot, 1 grün — die reparierte Verfälschung blieb grün, weil der
  Test symmetrische Zahlen benutzte (400 MB gesamt, 200 MB frei → 200 belegt):
  `gesamt - frei` und `frei` ergaben dort **denselben Wert**. Neu:
  `swap_belegt_ist_nicht_gleich_frei` (400 gesamt, 100 frei → 300, nicht 100).
  Zweiter Lauf: **15 rot, 0 grün**, Quelle per `cmp` zurückgelegt.
- **Die Zeittabelle der Idle-Animationen war über keinen Weg zu setzen**
  (04.12.2026). Der Eintrag vom 03.12. sagt „einstellbar, Grenze: nur über
  die Ablage (JSON)" — das war falsch, und zwar in beide Richtungen:
  `einstellungen.py` prüfte `filler_fenster` im **Minuten-Zweig**
  (`minuten_pruefen`), also war jede Tabelle „ungültig — nichts geändert";
  und der **Ladepfad** benutzt denselben Prüfer, eine von Hand geschriebene
  Tabelle fiel still auf die Vorgabe zurück („Vorgabe gilt"). Dritte Sperre:
  das Gateway ließ als `wert` nur Text, Zahl und Wahrheitswert durch — eine
  Liste war schon in der Form ein 400. Kein einziger Test setzte das Feld je;
  es war ein Feld ohne Wirkung.
  Belege: `test_einstellungen` 116 (vorher 107, das Feld kam nie vor);
  Gegenprobe `gegenprobe_einstellungen.py` 7/7 rot, davon zwei neue, die genau
  den alten Zustand wiederherstellen (`minuten_pruefen` statt
  `fenster_pruefen`, Tabelle ungeprüft durchgereicht).
- **Drei Gegenproben kopierten mit `cpio` — in der CI existiert es nicht**
  (03.12.2026). `counter-check-pairing`, `-portability` und `-manifest-only`
  bauten ihr Prüfverzeichnis mit
  `find … | cpio -pdm "$W" 2>/dev/null`. Auf Ubuntu fehlt `cpio`, der Befehl
  scheiterte, **und `2>/dev/null` verschluckte es**: Die Tests verglichen dann
  **null Dateien** und meldeten „Ausgangslage ist schon kaputt" — bzw. wurden
  rot, ohne etwas geprüft zu haben. Aufgefallen ist es erst, als `installer/`
  sich änderte und die Testauswahl die Gegenproben zum ersten Mal wirklich
  laufen ließ (`47201484565`). Jetzt `tar`, und ein Fehler beim Kopieren
  **bricht mit Exitcode 2 ab**, statt still weiterzulaufen.
  Belege: alle drei lokal rc 0, Gegenprobe im Pairing-Test weiter vollständig.
- **ty: 32 → 0 Befunde** (03.12.2026). Die letzten sieben Dateien:
  `app.py` (`led_melden`/`led_stand` an `Session` deklariert, `state.rt` an
  `State`, `hasattr(panel, "bei_taste")` durch `getattr` + lokale Prüfung
  ersetzt — **`hasattr` verengt bei ty nicht**), `telegram.py` (`on_state` als
  `Callable | None` mit lokaler Verengung; `env` als `Mapping[str, str]`, denn
  `os.environ` ist keine `dict`), `sitzung_socket.py` (Socket und Ablage lokal
  verengt), `ablage.py` (`extractfile` kann `None` liefern), `provider/base.py`
  (`letzte_werkzeuge`: Standard ist ein leeres Tupel, gesetzt wird eine Liste).
  **Der letzte Befund war die Wurzel:** `mood/schema.py` deklarierte
  `defaults() -> dict[str, dict]` — schlicht falsch. Die Werte sind Text,
  Zahlen, Wahrheitswerte, und einzelne Felder sind selbst Objekte. `object`
  war zu eng (sieben neue Fehler bei verschachtelten Zuweisungen);
  `dict[str, Any]` ist die ehrliche Beschreibung eines JSON-artigen Objekts —
  geprüft wird beim Einlesen, nicht vom Typsystem.
  Belege: mood 78, ablage 49, provider 44, sitzung_socket 46, agent 215,
  displays 46, avatar_socket 18; `ty check` meldet „All checks passed".
- **Modul-Dienste am echten Gerät geprobt — und ein Fehler gefunden, den die
  Attrappe nicht zeigen konnte** (03.12.2026, Pi). Ablauf: Testmodul
  angelegt, Unit mit `moduldienst_anlegen` eingespielt, `systemctl is-active`
  → `active`, Rückbau, Reste gesucht. **Befund:** `systemctl is-enabled`
  meldete **`static`** — die Unit hatte keinen `[Install]`-Abschnitt, also
  hätte `enable` nichts getan und der Dienst wäre nach einem **Neustart nicht
  wiedergekommen**. In der Attrappe war `enable` ein Erfolg; dass „läuft
  jetzt" und „läuft nach dem Boot" zwei verschiedene Dinge sind, zeigt erst
  das echte systemd. `unit_bauen` ergänzt den Abschnitt jetzt, wenn die
  mitgelieferte Unit keinen hat (ein eigener bleibt unangetastet und wird
  nicht verdoppelt) — mit Test, der genau das prüft.
  **Restlos sauber:** Unit, Nutzer, Dienst und `/run/chimera/<n>` waren nach
  dem Rückbau weg; die Gruppe bleibt (sie gehört mehreren Modulen). Der
  Manifest-Eintrag bleibt ebenfalls — er ist **Historie** („die kennt nur das
  Manifest", DESIGN), nicht ein Verzeichnis der Gegenwart. Der Test hat den
  Pi im Ausgangszustand hinterlassen (geprüft).
- **ty: 13 → 10 Paare, und eine veraltete Pillow-Konstante** (03.12.2026).
  `render/avatar.py`: `defaults()` ohne Rückgabetyp ließ ty jedes Feld als
  `dict[str, dict]` sehen; lokal annotiert. Die Persönlichkeits-Balken lasen
  `self.state.personality` ohne `None`-Prüfung — jetzt mit, statt beim Zeichnen
  abzustürzen. **Echter Fund:** `Image.ROTATE_180` stammt aus der Zeit vor
  Pillow 9.1; die Konstanten sind nach `Image.Transpose` gewandert und seit 10
  deprecated. In Pillow 11 existieren sie nur noch als dynamische Aliase — die
  ty nicht sieht und die irgendwann verschwinden. Jetzt
  `Image.Transpose.ROTATE_180`.
  Belege: avatar_socket 18, displays 46, selbstbild 26; Baseline 10.
- **ty: 16 → 13 Paare, und der Apparat deckt jetzt echte Lücken auf**
  (03.12.2026). `displays/mikro.py`: Parameter waren `object`, wurden aber
  indiziert — jetzt `numpy.typing.NDArray` über `TYPE_CHECKING` (numpy wird in
  den Funktionen lokal geladen, das Modul bleibt ohne numpy importierbar —
  geprüft). `app.py`: **acht** Attribute von `object` auf echte Typen
  (`renderer`, `panel`, `statusline`, `led`, `gesten`, `erinnerung`,
  `ambiente`, `audio`), dazu `_try_face` mit echtem Rückgabetyp. Der Wert ist
  nicht die Zahl: ty sieht jetzt **fehlende None-Prüfungen**, die unter
  `object` verborgen waren — `getattr(x, "p", None) is not None` gilt für ty
  nicht als Verengung, lokal auspacken hilft. `session.py`:
  `audio_bruecke`/`kostenpause_bruecke` deklariert (waren dynamisch gesetzt).
  **Eigener Fehler dabei:** Ein kurzer Ersetzungsanker traf **zwei** Stellen —
  auch den lokalen Import in einem `try`-Block — und erzeugte `invalid-syntax`.
  Gefunden vom nächsten ty-Lauf, repariert, mit `ast.parse` und vier
  Testläufen bestätigt. Lehre: bei kurzen Ankern die Trefferzahl prüfen.
  Belege: statuszeile 33, agent 215, displays 46, kostenpause 61; Baseline 13.
- **ty: 17 → 16 Paare** (03.12.2026). `display/feld.py`: `_breite` gab
  `rechts - links` zurück, die `textbbox` liefert aber `float` und der
  Rückgabetyp ist `int`. Jetzt `int(round(...))` — gerundet, nicht
  abgeschnitten; Abschneiden hätte die Breite systematisch zu klein gemacht
  und das Kürzen früher anspringen lassen, als es müsste.
  Bewusst gelassen: `displays/mikro.py` (Parameter sind `object`, werden aber
  indiziert — sauber nur mit numpy-Typen) und `mood/validate.py`
  (`defaults()` → `TypedDict` wäre der richtige Umbau).
- **ty: 22 → 17 Paare, und ein Fehler in der CI behoben** (03.12.2026).
  `displays/base.py`: `Panel` führte `bild_bytes` und `bereit` als
  **Attribute**, die Unterklassen (`nachhol`, `whisplay/panel`, `NullPanel`)
  als **Properties** — ty meldete „Read-only attribute overrides a writable
  attribute", und zwar zu Recht, auch wenn niemand schreibt. Jetzt beides als
  Property. `mood/blend.py` und `mood/validate.py`: `tuple(generator)` ist
  für ty `tuple[int, ...]`; der dort stehende `# type: ignore[return-value]`
  ist ein **mypy**-Kommentar, ty liest ihn nicht — deshalb blieb der Befund
  stehen, obwohl er „behoben" aussah. Jetzt fest ausgepackt.
  **Der CI-Fehler:** `Registry.call` liest `self.pause`, und die Attrappe
  `Reg(Registry)` in `test_denktext_rueckweg.py` überschrieb `__init__`
  **ohne** `super().__init__()` → `AttributeError: 'Reg' object has no
  attribute 'pause'`. Behoben an beiden Enden: `pause` ist jetzt zusätzlich
  **Klassenstandard** (trägt auch bei vergessenem `super()`), und die
  Attrappe ruft `super().__init__()`.
  Belege: test_displays 46, test_mood 78, test_denktext_rueckweg 8,
  test_kostenpause 61, test_provider 44, test_gateway_provider 60,
  test_verdichten 46, test_agent 215.
- **ty: 28 → 22 Datei-Regel-Paare** (03.12.2026). `agent/loop.py` prüfte
  `hasattr(self.history, "zeilenbereich")` — dynamisch, für ty unbeweisbar.
  Jetzt `isinstance(hist, Verlauf)`, und der Typ steht als Union
  (`Verlauf | list[dict]`): ohne Ablage eine Liste, mit Ablage ein `Verlauf`.
  `app.py`: `registry: object` → `"Registry"` (vorher konnte ty weder
  `available()` noch `tasks()` prüfen). **Dabei ein echter Fehler, vom Test
  gefunden:** `Verlauf` war nur unter `TYPE_CHECKING` importiert, `isinstance`
  braucht die Klasse aber zur **Laufzeit** — `test_verdichten` brach mit
  `NameError` ab. `from __future__ import annotations` macht nur Annotationen
  zu Strings, nicht `isinstance`-Ziele.
  Belege: test_agent 215, test_verdichten 46; Baseline 22, `ty_baseline.py` grün.
- **Drei Typbefunde abgearbeitet, einer davon ein echter Randfall**
  (03.12.2026). `render/avatar.py`: `jetzt - self.toke_letzte_zeit` stand mit
  einem optionalen Wert da — der Vorlauf setzt ihn zwar, aber das sieht nur,
  wer den Zweig liest. Jetzt lokal mit Rückfall (`0.0` ohne vorherigen
  Stand), für ty **und** für den Leser klar. `render/einstellungen.py`:
  `naechste[1] if naechste else bis` war immer wahr (die Schleife hat zwei
  Durchläufe); jetzt explizit `is None` — richtig, auch wenn die Liste
  einmal leer wäre. `provider/setup.py`: `anfragen` liefert ein Objekt, ohne
  Annotation hielt ty jede Feldlesung für `object`.
  Die Baseline schrumpft damit von **32 auf 28**.
- **ty-Baseline war umgebungsabhängig — in der CI rot** (03.12.2026). Der
  neue Job `typen` meldete `import-not-found` für `displays/*` und
  `render/avatar.py`: In der CI sind PIL und die Display-Pakete **nicht**
  installiert, auf dem Entwicklungsrechner schon. Die eingefrorene Liste war
  damit auf einem Rechner grün und auf dem anderen rot — eine Baseline, die
  vom Zustand des Systems abhängt, ist keine. Jetzt schließt die Prüfung
  `import-not-found` aus (mit Begründung im Code: sie soll **Codefehler**
  finden, nicht fehlende Pakete — dafür gibt es Installer und
  Install-Tests). **Riegel:** Der Test prüft, dass `--ignore
  import-not-found` wirklich übergeben wird (die Attrappe schreibt ihre
  Argumente); Gegenprobe gemessen (**Ausschluss entfernt → 2 FAIL**).
- **`display.sh`: `tmp_path` war der falsche Griff für einen Cache**
  (01.12.2026, von der CI gefunden). Beim Umstellen auf geprüfte Pfade hatte
  ich die Profil- und Feld-Caches über `tmp_path()` laufen lassen — das legt
  aber bei **jedem Aufruf ein neues Verzeichnis** an, also fand der zweite
  Aufruf den ersten nie wieder. Folge: `test-display-signatur` rot (2 FAIL),
  damit auch die Gegenproben. Jetzt eine eigene, **stabile** Ablage mit
  Prüfung (`_display_cache_dir`: `-d`/`-w`, sonst `/tmp` mit Warnung).
  `test-display-signatur` 19 ok, `counter-check-helfer` 21 ok,
  `counter-check-sohelper` 8 ok. Der Wächter prüft jetzt gezielt die vier
  Rückbau-Listen (gateway, sohelper, service, mojo) statt aller Dateien —
  Anzeige- und Zwischendateien haben eigene Prüfungen.

- **Der Rückbau konnte still nichts tun, wenn `TMPDIR` unbrauchbar war**
  (gemessen von pi500, 01.12.2026). Die Liste der zu löschenden Dateien ging
  nach `${TMPDIR:-/tmp}/…`; existierte das Verzeichnis nicht, landete sie
  nirgends, die Schleife las eine leere Datei und `rm -f` lief nie — bei
  Rückgabewert 0. Am Gerät hieße das: die Deinstallation räumt nicht auf und
  sagt nichts. Betroffen waren `gateway`, `sohelper`, `service`, `mojo`,
  `helfer` und `display`; alle nutzen jetzt `tmp_path()`, das auf `/tmp`
  ausweicht **und das sagt** (es gab die Funktion, sie wurde nur nicht
  benutzt). Beleg: `installer/tests/test-tmpfallback.sh` (3 ok) — prüft den
  Rückfall und dass keine Rückbau-Datei `TMPDIR` mehr ungeprüft nimmt.
  Nachgestellt mit `TMPDIR=/gibt/es/nicht`: vorher 3 FAIL im Gateway-Test,
  nachher 133 ok. Bleibt eine Unit liegen, die nicht im Manifest steht, wird
  sie **benannt**, zählt aber **nicht als Befund** — die Datei kann fremd sein,
  und ein Rückgabewert ≠ 0 würde eine korrekte Deinstallation als gescheitert
  melden (Frage von pi500, gemessen und mit Testfall belegt: 135 ok).

- **`counter-check-speicher` beweist wieder etwas** (01.12.2026). Vier seiner
  Verfälschungen griffen nicht, weil **kein Test den Dateischritt je zweimal
  laufen ließ** — jede Prüfung zu `dietpi-set_swapfile` erwartete 0. Neu in
  `test-speicher.sh`: ein zweiter Umbau mit gewechselter Karte (der
  Ausgangszustand bleibt der erste und trägt den alten Wert), ein Lauf mit
  gleicher Größe (Werkzeug bleibt ungerufen), ein fremder Verwalter
  (`rpi-swap`, nichts wird umgebaut) und ein Trockenlauf auf einer Karte ohne
  zram (Konfiguration wird nicht angelegt). Zwei Verfälschungen sind
  **entfallen**, weil sie nicht greifen können (`zram-ohne-zustand`,
  `rueckbau-ohne-sicherung` — beide mit Begründung im Skript; die zweite legt
  eine unerreichbare Sicherung offen, siehe ROADMAP). Die Datei steht jetzt
  als `ci` in `gegenproben-ci.txt` (69 s, auch unter busybox grün).

- **Modul 27 warnte über ein Binary, das erst Modul 55 ablegt** (01.12.2026, am
  Pi beim ersten Lauf nach der Umbenennung gesehen). Bei einem **neuen** Namen
  fällt das auf, bei einem alten nicht — dann liegt das Binary schon da. Die
  Warnung samt ``rc 1`` war deshalb ein Reihenfolge-Artefakt, kein Befund.
  Jetzt wird unterschieden: liegt im Startbaum eine Rust-Kapsel (``rust/``),
  kommt das Binary später und Modul 27 wartet still; fehlt sie ganz, bleibt es
  ein benannter Befund.
  Beleg: ``test-mojo.sh`` **85 ok**, zwei neue Prüfungen; Gegenprobe gemessen
  (alte Regel erzwungen → beide rot).

- **Die Zeitgrenze des DNS-Clients war unbewacht** (01.12.2026, Sweep).
  `dns::FRIST` ist die einzige Bremse zwischen dem Gateway und einem Resolver,
  der nicht antwortet — ohne sie hängt jeder Abruf, der über einen Namen geht.
  Gemessen: FRIST auf 9999 s gesetzt, **alle Tests blieben grün**.
  Jetzt gibt es einen Test, der einen **stillen Server** hinstellt und binnen
  6 s ein Ergebnis verlangt: mit der alten Frist (3 s) kommt der Fehler, mit
  einer unsinnigen nicht. Gegenprobe gemessen (FRIST 9999 s → rot).

### Sicherheit
- **tiny_http 0.12.0 -> 0.12.2 (RUSTSEC-2026-0729)** (29.12.2026). `cargo
  deny` meldete HTTP-Header-Injection ueber CR/LF in Headerwerten; behoben ab
  0.12.2. Nur `rust/Cargo.lock`, die Anforderung `0.12` traegt es; das
  Gateway-Binary ist mitgebaut (Stand 7398476). CI zu dd2934e war daran rot.
- **Rust-Abhängigkeiten nachgezogen: `cargo deny` war rot an `serde_json`**
  (09.12.2026, vom CI-Job gemeldet, nicht vom Code). Drei Advisories
  (`RUSTSEC-2026-0649` `RawValue` aus einer Map, `-0650` Stack-Überlauf beim
  Parsen tiefer Verschachtelung, `-0659` nicht-UTF-8-Fehlermeldung bei `bool`
  als Kartenschlüssel) und zwei **yanked** Crates (`serde` 1.0.229,
  `serde_core` 1.0.229). Jeder Rust-Lauf wurde damit rot — unabhängig davon,
  was im Commit stand.
  Neu: `serde_json` 1.0.154 → **1.0.157**, `serde`/`serde_core`/`serde_derive`
  1.0.229 → **1.0.230** (Cargo.lock).
  Belege: `cargo test -p chimera-gateway` **657 ok**; `cargo deny check`
  **advisories ok, bans ok, licenses ok, sources ok**.
- **Modul-Dienste anlegen: modular, idempotent, mit Rechte-Matrix**
  (03.12.2026, DESIGN 5v Punkt 4b). `installer/lib/moduldienst.sh` macht die
  Systemaufrufe (Nutzer, Unit, `systemctl`, Manifest), `chimera-gateway
  --modul-dienst-plan` entscheidet, **was** ein Dienst ist — inklusive
  Freigabeprüfung, damit der Installer keinen Dienst für ein nicht
  freigegebenes Modul anlegt. **Idempotent:** die Unit wird nur bei
  Abweichung geschrieben (sonst kein `daemon-reload`), ein laufender Dienst
  nicht neu gestartet, ein vorhandener Nutzer nicht neu angelegt.
  **Rechte:** gemeinsame Gruppe `chimera-modul` als Socket-Kanal
  (`Group=chimera-modul`, `RuntimeDirectoryMode=0750`, `UMask=0007` — ohne
  das entstünde der Socket mit 0755); das Gateway wird per `usermod -aG`
  aufgenommen. Bewusst nicht die Gateway-Gruppe: sonst läse jedes Modul
  alles, was dem Gateway gruppenlesbar gehört.
  Belege: `test-moduldienst.sh` 27 ok; Gegenprobe gemessen (**Idempotenz
  aus → 2 FAIL**).
- **Modul-Dienste: das Modul bringt seine Unit mit** (03.12.2026, DESIGN 5v
  Punkt 4b; Entscheidung smilez). `dienst.service` im Modulordner ist Teil
  der Prüfsumme — wer das Modul freigibt, gibt auch seine Unit frei. Neu:
  `moduldienst.rs` (Prüfung und Bau der Unit) und
  `chimera-gateway --modul-dienst <verzeichnis>`. **Die tragende Regel:** eine
  mitgelieferte Unit darf **kein `User=`/`Group=`** setzen (außer dem eigenen
  Modul-Nutzer) — sonst könnte sie `root` verlangen und die Trennung wäre
  Papier. Das Gateway ergänzt `User=`/`Group=chimera-modul-<name>` und
  `RuntimeDirectory` (räumt den Socket beim Beenden ab); `..` in
  `ExecStart`/`WorkingDirectory`/`EnvironmentFile` wird abgelehnt. Der Name
  ist enger als ein Verzeichnisname (nur `a-z0-9`, max. 24).
  Belege: 8 Tests; Gegenprobe gemessen (**User-Prüfung aus → rot**).
  Offen: das Anlegen im Installer (Nutzer, Unit, `systemctl`, Rückbau).
- **Modul-Dienste: eigene Logik als eigener Prozess** (03.12.2026, DESIGN 5v
  Punkt 4). Braucht ein Modul mehr als die Oberfläche, spricht es über einen
  Unix-Socket; das Gateway reicht `/api/<modul>/<op>` dorthin durch. Der
  Socket-Pfad ist eine **Konvention** (`$CHIMERA_MODUL_SOCKET_DIR/<name>.sock`,
  Vorgabe `/run/chimera`) und **kein Manifest-Feld** — ein Modul darf sein
  Ziel nicht selbst wählen, sonst zeigte es auf `sitzung.sock` und spräche mit
  dem Agenten statt mit dem Gateway. Grenzen beim Durchreichen: **5 s Frist**
  (kürzer als die 10 s der Sitzung — ein hängendes Modul darf keinen Aufruf
  blockieren) und **64 KiB** Körper; der Antwortweg ist nur JSON mit `ok`.
  Ohne Socket-Verzeichnis oder ohne Dienst: **503 mit Grund**, nicht 404 —
  die Auskunft „kein Dienst" ist etwas anderes als „gibt es nicht". Ein
  nicht freigegebenes Modul ergibt **404**, ohne Unterschied zu einem
  unbekannten Namen, damit die Antwort nichts verrät.
  **Dabei behoben:** Die Freigabe aus Punkt 2 war im Betrieb **gar nicht
  verdrahtet** — `starten` setzte `modul_freigaben` nie, nur die Tests taten
  es. Jetzt kommt sie aus `CHIMERA_MODUL_FREIGABEN` oder
  `<modulverzeichnis>/freigaben.json`. Ohne diesen Fund hätte Punkt 2 auf dem
  Gerät jedes nachgelegte Modul abgelehnt.
  Belege: Test reicht an einen echten Socket durch und prüft ohne/mit
  Freigabe; Gegenprobe gemessen (**Freigabeprüfung aus → rot**).
- **CSP für Modulseiten, und der Einstieg steht inline** (03.12.2026, DESIGN
  5v Punkt 3, letzter Teil). Das Brückendokument trägt jetzt
  `default-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none';
  frame-ancestors 'none'` und `script-src` **ohne** `unsafe-eval` — ein Modul
  im Sandkasten kann damit **nicht selbst ins Netz** und kein `eval` nutzen.
  Dafür wird der Modul-Einstieg inline eingebettet statt per `<script src>`:
  bei einem opaken Ursprung ist `'self'` wertlos, eine Host-Quelle müsste
  explizit genannt werden (der Adapter kennt den Host der Anfrage nicht) —
  und inline kann das Modul **kein weiteres Skript nachladen**. Preis: ein
  Escape für `</script` (sonst bricht das Modul aus dem Inline-Block aus).
  **Nebenbefund, mit dem Umbau behoben:** ein Modul ohne vorhandene
  Einstiegsdatei wurde vorher still geladen; jetzt antwortet die Route mit
  404 „Einstieg nicht gefunden".
  Belege: zwei Tests (`connect-src 'none'` gesetzt; `</script>` kommt nicht
  durch); Gegenproben gemessen (**Direktive entfernt → rot**, **Escape
  entfernt → rot**); 639 + 6 grün.
- **Nachgelegte Module laufen in der iframe-Kapselung** (03.12.2026, DESIGN 5v
  Punkt 3; Entscheidung smilez: „So umsetzen"). `zeigeModul` verzweigt nach
  `eingebaut`: ein nachgelegtes Modul landet in `<iframe sandbox="allow-scripts">`
  ohne `allow-same-origin` — opaker Ursprung, also **kein Cookie, kein
  `window.chimera`, kein Zugriff aufs Elternfenster**. Es lädt
  `/module/<name>/_bruecke.html`, ein Dokument, das das **Gateway** erzeugt;
  ein Modul, das eine eigene `_bruecke.html` mitbringt, wird ignoriert (und
  ohne Freigabe antwortet die Route mit 404). Die Brücke baut
  `window.chimera` aus `postMessage`; der Rahmen prüft
  `event.source === iframe.contentWindow` — der Ursprung ist „null" und taugt
  nicht als Kennzeichen. Eingebaute Module laufen unverändert im Rahmen.
  **Der iframe läuft im Browser des Clients, nicht auf dem Pi** — die
  Bare-Metal-Entscheidung (keine Container) bleibt unberührt.
  **Benannte Grenze:** die CSP (`connect-src`, `eval`) ist noch nicht gesetzt.
  Belege: Rust-Test `die_bruecke_kommt_vom_gateway_und_nie_aus_dem_modul`
  (ohne Freigabe 404, mit Freigabe 200, Modul-Inhalt kommt nicht durch);
  Gegenprobe gemessen (**Brückenroute aus → Test rot**).
- **Nachgelegte Module laufen nicht mehr ohne Freigabe** (03.12.2026,
  DESIGN 5v Punkt 2). Vorher prüfte nur das Manifest — ein Modul unter
  `/opt/chimera/web/module/` wurde gefunden und **geladen**, im selben
  Ursprung wie der Rahmen, mit dem Cookie des Nutzers und `window.chimera`.
  Genau dieser Befund steht seit 31.10. in Regel 5v; gebaut war er nicht.
  Jetzt gilt: `config/module/freigaben.json` (0600, atomar) hält je Modul
  Prüfsumme **und** freigegebene Rechte; ohne gültigen Eintrag wird das
  Modul nicht geladen und der Grund genannt („nicht freigegeben",
  „Inhalt geändert (freigegeben …, jetzt …)", „Recht nicht mit freigegeben").
  Die Summe kommt aus `modul_vorlage::pruefsumme` — derselben Funktion, die
  `--module-pruefen` anzeigt. Fehlt die Ablage, ist nichts freigegeben.
  Belege: `modulfreigabe` 7 Unit-Tests; `ein_neues_verzeichnis_…` prüft
  jetzt **beides** (ohne Freigabe nicht geladen, mit Freigabe schon);
  Gegenprobe gemessen (**Freigabe wirkungslos → Test rot**); 637 + 6 grün.
- **Echte Netzdaten aus Tests und Doku entfernt** (02.12.2026): In
  `ssh.rs`, `ziel.rs` und `tailscale.rs` standen Testadressen aus dem
  Betreibernetz (`192.0.2.x`) sowie eine gültige Gerätezuordnung
  (`chimera-pi` = Adresse aus `100.64.0.0/10`) — auch im `CHANGELOG`. Kein
  Secret, aber Netztopologie: sie verrät Aufbau und Gerätenamen des
  Betreibers. Jetzt neutrale Werte, die die Testaussage erhalten:
  `192.168.77.x` (weiter ein privates Netz, aber nicht seins) und
  eine CGNAT-Adresse (aus Oktetten gebaut). **Die Aussagen selbst sind
  unverändert** — geprüft, weil die Gegenprobe weiter greift: mit entfernter
  Bereichsprüfung (`is_private()`) wird `eigene_bereiche_werden_erkannt` rot.
  Belegt: 630 + 6 Unit-Tests grün.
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
- **Der Neustart-Thread bleibt unbewacht** (01.12.2026, Sweep; benannt statt
  geparkt). `web::neustart_anfordern` startet einen Thread, der nach 1,5 s
  `process::exit(3)` ruft. Wird der Thread nicht gestartet, bleibt kein Test
  rot — die Wirkung ist der Prozess-Tod, und den kann ein Test nicht auslösen,
  ohne den Runner zu töten. Das ist **kein vergessener** Wächter, sondern ein
  nicht in-process prüfbarer; ein Nachweis braucht einen **Subprozess-Test**.
  Steht als Punkt in `docs/ROADMAP.md` und im Code an der Funktion.

- **Die Fälschungsabwehr im DNS-Client war unbewacht** (01.12.2026, Sweep).
  Zwei Zeilen prüfen, ob eine Antwort überhaupt zu meiner Frage gehört: kommt
  sie von einer **anderen Adresse**, und trägt sie meine **Kennung**? Beides
  ist der Anfang einer Fälschung — ohne die Prüfung nimmt der Client die erste
  Antwort, die ankommt, und wer zuerst schickt, gewinnt.
  Gemessen: beide Zeilen entfernt, **alle 6 Tests grün**. Jetzt steht die
  Prüfung in `antwort_pruefen` mit zwei eigenen Tests (fremde Kennung, fremde
  Quelle), und die Gegenprobe fällt, wenn die Zeile fehlt.
  Nebenbei gelernt: die Prüfung vergleicht **Adressen, nicht Ports** — ein
  erster Test mit `127.0.0.1:9999` gegen `127.0.0.1:53` blieb grün, weil die
  IP dieselbe ist.

- **Die Resolver-Naht war unbewacht** (01.12.2026, beim Mutations-Sweep
  gefunden). Das Gateway fragt einen eingerichteten DNS-Server
  (`CHIMERA_DNS_SERVER`) — aber kein Test fiel, als ich den Zweig aus
  `ziel::aufloesen` entfernte: alle 621 Tests blieben grün. „Das Gateway löst
  selbst auf" war damit eine Behauptung.
  Jetzt gibt es einen Test mit einem **echten UDP-DNS-Server** im Test, der A
  und AAAA beantwortet und mitzählt: ohne den Zweig wird er nicht gefragt und
  der Test fällt. Gegenprobe gemessen (Zweig entfernt → rot).

- **`quota.rs` prüft die Anbieter-Adresse wie der Chat-Weg.** Ein Eintrag ohne
  Schema wird im Guthaben-Eintrag als `hinweis` benannt, mit dem Zustand
  „unbekannt" — statt eine Zahl zu erfinden oder „nicht erreichbar" zu melden.
  Beleg: `quota::basis_tests`, Gegenprobe gemessen (Prüfung entfernt → rot).
- **Ein Zeittest der Rust-Suite wackelte** (01.12.2026):
  `pixel::ein_panel_in_wenigen_millisekunden` verglich den **Mittelwert** von
  20 Bildern mit 6,46 ms und riss im vollen Lauf (609 Tests parallel), während
  er einzeln grün war. Jetzt zählt der **Bestwert**: ein Mittelwert misst den
  Scheduler mit, das Minimum kommt dem bei, was der Algorithmus kostet. Die
  Zusage bleibt dieselbe Zahl.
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
- **Modelle ohne Werkzeug-Schnittstelle** fallen auf Werkzeugaufrufe im
  Text zurück (`TOOL: name {...}` oder JSON) — der wird ausgeführt und
  einmal gerügt. Standard sind native `tool_calls` (`_nativ = True`,
  Werkzeugschemata gehen mit) seit 15.11.2026.
- **Nur ein Panel ist gebaut** (Whisplay). E-Paper und ST7789 sind
  entworfen (`docs/DISPLAYS.md`), nicht umgesetzt.
- **Einen eigenen Weg „nur den unteren Rand schicken" gibt es nicht.**
  Der Schalter `nur_zeile` ist vorgesehen, hat aber keine Wirkung; nötig
  ist er auch nicht mehr: seit 03.11.2026 (`3b4f824`) schreibt das
  Whisplay-Panel nur die **geänderten Rechtecke**
  (`aenderungsrechtecke`/`ausschnitt` in `displays/base.py`) — ein
  unverändertes Bild kostet keinen Schreibaufruf. Die SPI-Zahl (28,1 von
  39,3 ms) gilt nur noch für ein volles Bild.
- **Die Statuszeile kennt keine gesichtsabhängigen Einstellungen.** Der
  Platz dafür ist vorgesehen (die Vorlage hat `[text_overlay]` je
  Charakter), bleibt aber leer, solange es keine Gesichter als Pakete
  gibt.
- **Die Statuszeile nutzt die Standardschrift von Pillow.** Sie ist klein
  und nicht auf 240 Pixel Breite abgestimmt; eine eigene Schrift ist
  nicht ausgesucht.
- **Bei Hitze wird die Anzeige nicht gedrosselt.** Gemessen und gezeigt
  wird sie: der Renderer liest `cpu_temp` aus `thermal_path`, `hitze_takt`
  setzt ab `HITZE_KRITISCH_C` den Zustand `heiss`, das Gesicht zeigt Lider
  und Schweiß (`thermal_droopy`). Was fehlt: weniger Fläche neu zeichnen
  bzw. nur die Statuszeile (Roadmap „Anzeige an die Temperatur koppeln").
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
- **ACP gegen acp-tck v0.6.0: MANDATORY 41/41, `conformant: true`**
  (30.12.2026). Mit der Sitzungs-Attrappe (`tests/acp_tck_attrappe.py`, kein
  Modell) und Antwortzeit 2,5 s, damit `session/cancel` während eines Zuges
  ankommt: 64 bestanden, 1 FAIL (ACP-SESSION-004, ADVISORY), 118 übersprungen
  (Capability-Zeilen nicht angebotener Fähigkeiten); MANDATORY 41 bestanden,
  0 FAIL, 0 SKIPPED. Vorher (Stand 29.12.): 6 FAIL, `conformant: false`.
  Grenze: der TCK heißt selbst experimentell, `conformant` ist kein
  offizielles Urteil. Volle Rust-Suiten danach: `chimera-acp` 29,
  `chimera-gateway` 665 + 8 + 3 + 6. Gegenprobe `tests/gegenprobe_acp_tck.py`
  3/3 rot (Wächter vor `initialize`, `cwd`-Prüfung, fester Sitzungsname
  wieder hergestellt — jeder Test rot an der erwarteten Stelle).
- **Zwei Testfehler der CI zu 54fdf13 (Tests, nicht Rust)** (29.12.2026).
  `tests/test_dienst.py` verband sich einmalig in das Fenster zwischen `bind`
  und `listen` (Socket-Datei da, noch keine Annahme) -> `connect` warf
  OSError, „Sitzungs-Socket antwortet: False" (im CI 29.12., lokal 19 ok);
  jetzt wird der connect bis zur Frist wiederholt. Und der Anker
  `kanal-im-nutzertext` in `tests/gegenprobe_systemmeldungen.py` zeigte auf
  die alte einzeilige `agent.run(...)`-Zeile (heute zweizeilig mit
  `dateien=dateien or None`) -> auf die heutige Stelle neu gefasst;
  Gegenprobe 9/9 rot.
- **Anker der chat_dateien-Gegenprobe neu gefasst** (29.12.2026). Der Anker
  `kwargs["dateien"] = dateien` steht nicht mehr in `session.py` (jetzt
  `dateien=dateien or None` am `agent.run`-Aufruf); die Anker-Pruefung meldete
  ihn als Neuen Toten. Mutation an der heutigen Stelle neu gefasst; Gegenprobe
  `tests/gegenprobe_chat_dateien.py` 3/3 rot, `tests/test_gegenproben_anker.py`
  387 Anker, 0 Befunde.
- **Gemeinsamer ACP-Kern-Test: 3 ok, Gegenprobe 2/2 rot** (29.12.2026).
  `cargo test -p chimera-gateway --test acp_transporte`: 3 bestanden
  (`gemeinsamer_kern_test_ueber_alle_transporte`,
  `kaputte_zeile_beendet_keinen_transport`,
  `cancel_bekommt_ueber_keinen_transport_eine_antwort`); volle Suiten
  `chimera-acp` 25 ok, `chimera-gateway` 665 + 8 + 3 ok. Gegenprobe
  `tests/gegenprobe_acp_transporte.py`: KeinObjekt-Zweig zurück auf
  `Ende::Fehler` → `kaputte_zeile_beendet_keinen_transport` rot; Umschlag
  wieder weggelassen → `gemeinsamer_kern_test_…` rot (2/2, Meldungen
  gelesen).
- **Der Neustart-Knopf ist am gebauten Binary belegt (Subprozess-Test)**
  (21.12.2026, ROADMAP „Der Neustart-Thread ist unbewacht"). `web::
  neustart_anfordern` beendet das Gateway nach 1,5 s mit Exitcode 3
  (systemd `Restart=on-failure`) — in-process ist das nicht prüfbar, weil der
  Test-Runner stürbe: eine Mutation, die den Thread weglässt, blieb grün.
  Neu: `rust/crates/gateway/tests/neustart_subprozess.rs` startet das Binary
  mit eigenem Socket/Zustand in einem Temp-Ordner (`--dienst --socket`,
  `CHIMERA_WEB_*`), meldet sich mit `POST /api/login` an, ruft
  `POST /api/status/neustart` mit `{"dienst":"chimera-gateway"}` (Marke
  `X-Chimera: 1`) und misst: Antwort 200, Prozess endet mit Code **3**.
  Was danach kommt (systemd startet neu), belegt der Test nicht — systemd
  gibt es dort nicht. Gegenprobe: `tests/gegenprobe_neustart_subprozess.py`
  setzt `exit(3)` → `exit(0)` und baut neu → Test rot an „Exitcode 3".
- **Die Guthaben- und Verbrauchsanzeige hat einen Test** (11.12.2026, ROADMAP
  „Der JS-Test für die Guthaben- und Verbrauchsanzeige fehlt"). `konten.js`
  hatte bis dahin keinen: die Anzeige war im Browser gesehen (6,60 USD +
  165,70 CNY = 29,02 €, Ollama „kein Guthaben nötig", Kurszeile), aber kein
  Autotest hätte gemerkt, wenn sie kaputtgeht. Neu: `tests/js/konten_anzeige.mjs`
  lädt die **echte** Datei in Node mit DOM-Ersatz und prüft die drei Fälle
  (Anbieter mit Pools, ohne Guthabenbedarf, mit Fehler) plus Kurszeile,
  fehlenden Kurs, Abrechnung und den Verbrauchsreiter mit Balken —
  **64 ok**. Beleg, dass jede Zusage wirklich bricht:
  `tests/gegenprobe_konten_anzeige.py` **10/10 rot**, Meldung je Mutant
  gelesen. Eine Mutation war zuerst tot (`r.tag || []` greift nicht, weil
  `tag: []` truthy ist) — der Befund „Test blieb grün" galt der Mutation,
  nicht dem Test; neu gefasst auf `if (!tage.length) {`.
  Rahmen: `tests/test_konten_anzeige_js.py` (ohne `node` übersprungen, nicht
  grün); `tools/testauswahl.py` nimmt ihn bei Änderungen an `konten.js` mit.
- **Die Modulablage hat jetzt eine Gegenprobe** (09.12.2026, Fortsetzung von
  „Web-Module kommen aus dem Repo"). Zwei Mutationen in `counter-check-gateway2`:
  `module-fehlen` (der Kopier-Aufruf fällt weg → „Modul-Datei liegt am Ziel"
  fehlt) und `modul-nicht-idempotent` (der Prüfsummen-Vergleich fällt weg → bei
  jedem Lauf wird kopiert, „zweiter Lauf kopiert nichts" fehlt).
  Der erste Anlauf traf **nichts** und blieb grün: `|` war das Trennzeichen der
  sed-Ersetzung, und eine nackte `[` beginnt in BRE eine Zeichenklasse. Jetzt
  `#` als Trenner und `\[` escaped — beide Mutanten von Hand gefahren, die
  Meldung gelesen (nicht nur den Rückgabecode).
- **„Nur rechnen, wenn sichtbar" ist jetzt belegt, nicht nur gebaut**
  (04.12.2026). Die Regel besteht seit dem 25.11. (`IntersectionObserver` +
  `visibilitychange`, „die anderen mirrors dürfen auch nur berechnet werden
  wenn sie sichtbar sind"), geprüft war sie nie — und der ROADMAP-Punkt
  behauptete sogar, der Beobachter fehle ganz. Neu:
  `tests/js/anzeige_sichtbarkeit.mjs`, 17 Prüfungen an der **echten**
  `anzeige.js` mit minimalem DOM-Ersatz: kein Abruf bei `_imBild === false`
  (auch wenn der Takt gerade lief), versteckter Reiter hält an und weckt
  wieder, der Beobachter schaltet `_imBild` und hält den Takt an, und
  `disconnectedCallback` meldet ihn ab.
  **Beim Schreiben fiel der eigene Testfehler auf:** die erste Fassung
  leerte die Zeitgeber-Liste, bevor die Beobachter-Meldung kam — damit blieb
  die Verfälschung „clearTimeout fällt weg" **grün**, weil es nichts zu
  löschen gab. Erst die Zeile „vor der Meldung: ein Takt steht" hat den Test
  scharf gemacht (17 statt 16 Prüfungen).
  Belege: 17 ok; Gegenprobe `gegenprobe_anzeige_sichtbarkeit.py` 3/3 rot
  (Sichtbarkeit in `_runde` nicht geprüft, Beobachter hält nicht an,
  Abmelden trennt nicht).
- **Die CSP der Modulseite und der Namensschutz haben jetzt Wächter, die
  wirklich fallen** (04.12.2026, `web.rs`/`tests.rs`, `rust/gegenprobe-web.sh`):
  Die Zusage „Netz zu, kein eval, Richtlinie vor dem Modulcode“ stand im Test
  nur als `contains("connect-src 'none'")` — vorhanden, aber ohne
  Gegenprobe, und **die Reihenfolge** prüfte niemand (eine `<meta>`-CSP gilt
  nur für das, was nach ihr kommt; stünde sie hinter dem Modulcode, liefe der
  Modulcode ohne sie). Neu: `!contains("unsafe-eval")` und ein
  Positionsvergleich `CSP < Modulcode`.
  Dazu kam der Fund, den die Gegenprobe selbst auslöste: die Mutation
  „nachgelegtes Modul ersetzt eingebautes“ blieb **grün** — kein Test legte
  je ein Verzeichnis namens `chat` an. Jetzt
  `ein_nachgelegtes_modul_ueberschreibt_kein_eingebautes` (genau ein Modul
  dieses Namens, `eingebaut`, eingebauter Einstieg, Grund „schon vergeben“
  im Befund).
  Dritter Fund derselben Sorte: die Mutation „Passwort immer richtig“ fand
  ihren Anker nicht mehr (`&z.hash` → `&z.hash_kopie()`), **lief also seit
  einem Umbau ins Leere**. Ein nicht anwendbares Muster zählt jetzt als
  eigener Fehlerzähler, statt `ROT` auf einen Negativwert zu setzen.
  **Belege:** `cargo test -p chimera-gateway web` → 94 grün; Gegenprobe über
  alle 20 Mutationen → **20 rot, 0 grün, 0 nicht anwendbar**, Quelle danach
  per `cmp` unverändert.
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
  der Prozessliste, danach gelöscht). Der Pi ist **`chimera-pi`** (Adresse hier bewusst nicht genannt).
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
