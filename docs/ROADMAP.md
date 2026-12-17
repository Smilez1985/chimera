# Chimera — Roadmap

Was noch fehlt, nach Priorität. Entscheidungen und Begründungen stehen in
`docs/DESIGN.md`, nicht hier. **Erledigtes steht ausschließlich im
`CHANGELOG.md`** — hier steht nur, was aussteht; ein Haken gibt es deshalb
nicht mehr.

Stand: 2026-11-10. Pre-Alpha.

---

## Offen aus dem 16.11.2026

Aus der Sitzung, in der Chatfenster, Reiter „Einstellungen" und die
SSRF-Sperre gebaut wurden. **Erledigtes steht im CHANGELOG**, hier nur der
Rest.

- **Modultexte auf Englisch** — die Hülle (Anmeldung, Abmelden, Warnstreifen)
  und die Reiterbeschriftung sind zweisprachig, die Texte *in* den Modulen
  sind deutsch. Dafür braucht jedes Modul eine Sprachtabelle an
  `window.chimera.sprache`. Kein Umbau der Logik, nur Texte.
- **Sprache der Browsersprache folgen** — heute gilt ohne Merker die
  Browsersprache nur für die Reiter; die Hülle fällt auf Deutsch zurück,
  wenn der Merker fehlt (bewusst, weil die Modultexte deutsch sind). Mit
  Punkt „Modultexte auf Englisch" wird das eine Entscheidung wert.

## Offen aus dem 25.11.2026 (Gesicht, Speicher, Telegram)

Aus der Sitzung, in der Zustandsvorrang, Idle-Filler, Denkgesicht, die
Speicherwarnung und der automatische Gateway-Neustart gebaut wurden.
**Gebautes steht im `CHANGELOG`**, hier nur der Rest.

- **Dienst-Socket: kein Fehler, ein vergessenes `flush()`** (geklärt 27.11.
  00:25): die Abbrüche („Resource temporarily unavailable") kamen von meinem
  Messclient — `socket.makefile("rwb")` in Python ist ein *gepufferter*
  RWPair, dessen Schreibpuffer ohne `flush()` nie hinausgeht. Mit `flush()`
  antwortet jede Op; `freigabe_setzen` hat den Modus gesetzt und die Wacht
  ihren Vorschlag abgelegt. **Lehre:** vor „das Gegenüber ist kaputt" erst den
  eigenen Client prüfen — dieselbe Klasse wie die 448-ms-Messung.
- **`geraeteaustausch` 1.19.25 aus der Ablage holen**, sobald s25 veröffentlicht
  (Sommer 02:45/12:00, Altlasten ersetzen, Retry mit Erfolgskontrolle,
  `pause.py wecker`). Hier läuft 1.19.19; die Nacht hat damit getragen.
- **Sicherung sieht die tmpfs nicht** (gemessen 27.11. 00:28): `chimera-gateway`
  läuft mit `PrivateTmp=yes` — im Namensraum des Dienstes ist `/tmp` **leer**
  (0 Einträge), während es als root 7 Dateien enthält. `/run` dagegen ist
  geteilt (275 reguläre Dateien sichtbar, u. a. `chimera/anzeige.env`).
  Die frühere Meldung „gesichert 0 Dateien" **ohne** Fehlerzeile ist geklärt
  (27.11.): es war die 10-Minuten-Regel — im Zielordner lagen 371 Dateien von
  23:50, kopiert wurde nichts, und die Zeile sagte es nicht. Sie lautet jetzt
  „Sicherung nicht fällig (höchstens alle 10 Minuten)".
  **Offen bleibt**: im Namensraum des Dienstes ist `/tmp` leer, die Sicherung
  sieht die dortigen tmpfs-Inhalte also gar nicht. Zu entscheiden ist, wo
  gesichert werden muss — nicht `PrivateTmp=no` setzen, das schwächt die
  Isolation.
- **Zeichenpfad nach Rust** (eigenes Vorhaben, am 26.11. gemessen): der
  Agent hält `numpy` (14 MB RSS samt OpenBLAS) nur für `to_rgb565` in
  `displays/base.py` — 6,46 ms je Bild. Ausgelagert in den Gateway-Prozess
  kostet die Rechnung nur 0,85 ms, aber der **Transport** schlägt alles:
  201 KB RGB rein, 134 KB RGB565 raus, gemessen 35 ms je Bild (davon 11 ms
  Lesen/JSON, ~24 ms base64, 1,78 ms Rechnung) — bei 15 Bildern/s unbrauchbar.
  Deshalb bleibt numpy vorerst. Der Ausweg ist nicht eine andere Kodierung,
  sondern **der ganze Zeichenpfad im Rust-Binary**: dann fällt der Transport
  weg, mit ihm PIL und numpy. Voraussetzung: Bildaufbau (Mood-Felder,
  Partikel, Gesicht) portieren.
- **RAM-Wächter, eingreifender Teil** (DESIGN, Regel „Speicherwacht"): den
  größten Verbraucher benennen (RSS, Startbefehl), Vorschlag pausieren
  (SIGSTOP) oder beenden, **nur nach Freigabe**; ausgenommen PID 1,
  `chimera.service`, `chimera-gateway.service`, `systemd-*`; Warnton, LED rot;
  **vor OOM** geordnet neu starten (tmpfs-Inhalte und Protokolle sichern,
  `sync`, `reboot`), wenn niemand reagiert; alles protokollieren. Mojo
  liefert den Befund (`mojo.rs:913`).
  **Stand 28.11.:** Pausieren *und* Beenden sind verdrahtet (Werkzeuge
  `prozess_pausieren`/`prozess_beenden`, Freigabe je Ziel, Ausnahmen,
  SIGTERM→SIGKILL mit Frist), dazu Warnton und LED rot beim Übergang in
  `speicher`.
  **Der geordnete Neustart vor OOM ist VERWORFEN (29.11.2026, nach Messung)** —
  er stand hier bis 12.12.2026 noch als offen, während DESIGN „Speicherwacht"
  ihn längst verworfen hatte: zwei Wahrheiten, gefunden bei einer
  Dokumentprüfung. Begründung steht dort: am Gerät gemessen 462 MB RAM,
  343 MB verfügbar (72 %), zram 347 MB, 16-GB-Swap, `vm.swappiness = 1` — der
  Kernel lagert aus, ein OOM-Kill ist praktisch ausgeschlossen; der reale
  Notfall ist Thrashing, und ein Automatik-Neustart träfe entweder nie ein
  oder genau den falschen Fall. Der Punkt ist damit erledigt, nicht offen.
- **CPU-Hitze wird bei Kritisch ein eigener Mood**: heute nur Überlagerung
  (Lider, Schweiß > 60/70 °C). Bei bedrohlichen Werten soll ein eigener, die
  anderen verdrängender Ausdruck die Dringlichkeit zeigen — **ohne** harten
  Eingriff, außer im Fehlerfall (hängende Schleife) und zum Schutz vor
  Hardwareschaden.
- **Telegram `/model` als Menü**: heute eine Textliste, und die Antwort
  wartet auf die **Live-Abfrage** der Anbietermodelle (am Gerät spürbar
  langsam). Gewünscht: Inline-Tastatur wie im Fork von openclawgotchi, und
  die Abfrage erst nach einer kurzen „hole Modelle …"-Antwort.
- **Gesicht auf der Anmelde-Maske**: eigenes, ziehbares Spiegelbild, das nur
  lebt, solange die Maske da ist; danach nicht weiterrechnen. Braucht eine
  offene Route für das nackte Bild (alles andere verlangt eine Sitzung).
- **Verbindliche Fassung für LED und Speicherwacht:**
  `shared/chimera/spec/2026-11-26-led-und-speicherwacht.md` (LED kennt alle
  Farben und alle Muster samt Morse/SOS; Wächter sichert Protokolle und tmpfs
  **sofort und ohne Rückfrage**, invasiv nur mit Freigabe, handelnd ohne
  Wartezeit nur bei drohendem Schaden).

## Offen aus dem 28.11.2026 (Rollen)

- **Automatischer Neustart bei Speicherstufe 3 — verworfen (29.11.2026).**
  Begründung mit Messwerten in DESIGN, Regel „Speicherwacht": zram + 16 GB Swap
  + `swappiness=1` machen einen OOM-Kill praktisch unmöglich, der reale Notfall
  ist Thrashing. Wer ihn wieder einbauen will, muss zuerst diese Messung
  widerlegen.
- **`CAP_KILL` für den Läufer prüfen.** Der Wächter soll Befehle beenden, die
  der Agent gestartet hat — die laufen als `chimera-run` und sind damit für
  ihn erreichbar. Soll er auch *fremde* Prozesse anhalten dürfen (etwa einen
  Dienst eines anderen Nutzers), braucht er `CAP_KILL`; das ist eine eigene
  Entscheidung, kein Nebenprodukt.
- **`git` läuft im Gateway.** Nach der Drei-Rollen-Regel ist das zulässig,
  weil das argv im Code gebaut wird — aber es ist die einzige Stelle, an der
  „Netz" und „Programmstart" in einem Prozess liegen. Wenn dort ein zweiter
  Fall dazukommt, gehört das geprüft.

## Offen aus dem 04.12.2026 (Gegenproben und Prüfwerkzeuge)

Aus dem Tag, an dem der Anker-Prüfer entstand (`tools/gegenproben_pruefen.py`,
346 Anker). **Erledigtes steht im CHANGELOG**, hier nur der Rest.

- **Die 16 Rust-Gegenproben sind alle gelaufen und belegt** (05.12.2026):
  `web`, `status`, `vorlage`, `daten`, `mojo`, `abruf`, `chatwahl`, `denken`,
  `freigaben`, `netzsuche`, `quota`, `ssh`, `telegram`, `wahl`, `anbieter`,
  `deepseek` — jedes Skript `rc=0`, **0 grün**. Ergebnis und jeder Befund
  stehen im CHANGELOG. Am teuersten war `telegram` (22 Fälle à ~6 min: jede
  Mutation baut das Crate in ein eigenes `CARGO_TARGET_DIR`).
- **`tools/gegenproben-befunde.txt` ist leer** — heißt: kein Anker tot, keiner
  mehrdeutig. Der Wächter schlägt beim nächsten neuen Befund an.
- **Das Verhalten von `mut` selbst ist die nächste Lücke, die auffallen wird:**
  Alle Skripte ersetzen mit `s.replace(a, b, 1)`. Ein Anker, der eine Zusage
  an *mehreren* Stellen trägt (etwa „jede Web-Tür prüft das Recht"), kann so
  nur eine Stelle brechen. Der Prüfer verlangt heute Eindeutigkeit — das ist
  die sichere Seite, kostet aber Abdeckung. Wer das ändern will, braucht
  einen Schalter „alle Fundstellen" im Werkzeug **und** eine Aussage im
  Prüfer, dass Mehrfachtreffer dann erlaubt sind (sonst meldet er sie weiter).

## Offen aus dem 16./17.12.2026 (Nacht auf den 17.12.)

Aus der Nacht, in der der Web-Chat viermal „Da ging gerade etwas schief"
meldete (00:34–00:40) und die Ursache im Ollama-Server lag, nicht im Timeout.

- **Ollama liefert seinen Fehler mit HTTP 200 — und Chimera verschluckt ihn.**
  Gemessen 17.12.2026: Ollama @ 192.0.2.100:11434 (Beispiel-Adresse) antwortet auf den
  Web-Chat mit `{"error": "XML syntax error on line 3: unexpected end element
  </parameter>"}` und Status **200** (kein `message`-Objekt). `provider/ollama.py`
  liest nur `data.message.content` und `data.message.thinking` — der Fehlertext
  kommt nie an: gemeldet wird „Ollama lieferte eine leere Antwort." (viermal
  im Dienst-Log: 00:36:01, 00:37:11, 00:37:52, 00:40:49, je ~30 s Aufruf).
  Zu tun: `if data.get("error"): raise LLMError("Ollama: " + data["error"])`,
  dazu ein Test mit einer 200-Antwort, die nur `error` trägt. Der XML-Fehler
  selbst ist Sache des Ollama-Servers (kaputtes Tag in der Modellausgabe des
  Tool-Call-Parsers; am PC nachzustellen).
- **Der Verlauf hat keine Obergrenze.** 237 Nachrichten = **30.885
  Prompt-Token von 32.768** (`/api/ps` des Modells qwen3.8:27b-q8_0,
  ctx 32768) — 94 % des Fensters. `context_window` steht am Provider
  (`ollama.py`, 32 000), wird im Loop aber nicht benutzt; eine Kürzung fehlt
  (`grep` auf `kürzen/trim/context_window` in `loop.py`: nichts). Zu tun:
  Verlauf begrenzen (nach Token, nicht nach Nachrichten) und den vorhandenen
  Denk-Block-Weg nutzen; vorher messen, ab welcher Füllung die Antworten
  leer werden.
- **Verdichtung nach dem Papier fehlt (LTSC / Wörterbuch-Makros).** Papier
  „Kontext aus Chathistorie" (14.11.2026, `analyse/2026-11-14-kontext-kompression.md`),
  im DESIGN bewertet: **Stufe 1 (In-Context-Wörterbuch) übernehmbar** —
  wiederkehrende Phrasen durch Makros `[1]`, `[2]` ersetzen, Wörterbuch vorn
  im Prompt; größter Hebel: Systemprompt und Werkzeugliste. Stufe 2
  (Trägerwörter) verworfen. Gebaut ist davon **nichts** — gebaut ist die
  mechanische Verdichtung (14.11.2026), die den Prompt nicht verkleinert.
  Reihenfolge: erst das Wörterbuch, klein, prüfbar, Gewinn als Token-Differenz
  vor/nach gemessen (die 18–27 % des Papiers sind unbelegt).
- **Programmname im `ping`**: `rust/crates/sohelper/src/main.rs:611` gibt
  `"programm": "chimera-sohelper"` — auch der Runner antwortet so (er
  `include!`t `main.rs`). Kosmetisch, aber irreführend; Name aus
  `env!("CARGO_BIN_NAME")` wie bei `--version`.
- **Denktext am Gerät ungeprüft**: der Verlauf enthält **0 Einträge mit
  `gedacht`** (geprüft 17.12. 01:00). Die Kette ist per Rust-Test
  (`denktext_geht_mit_einer_antwort_mit`) und JS-Test belegt, aber nie mit
  einem echten `message.thinking` am Web-Chat gesehen. Prüfpunkt: Antwort im
  Web-Chat, Streifen „Denken (n Zeichen)".
- **Chimeras eigene Gegenprobe**: `skill-creator` einmal echt benutzen
  („erst dann gilt er als gebaut, nicht als Entwurf").
- **Design-Kur**: `docs/DESIGN.md` hat 8.449 Zeilen, `GESCHICHTE.md` 95; der
  Umzug (Grund bleibt, Entwurf geht, Verweis) ist erst am Abschnitt „Ambiente"
  gemacht. Wächter: `test_regelnamen`.
- **Scrub-Rest (private Heimnetz-Adresse)**: die Zweige und Tags sind bereinigt
  (filter-repo, 13.12.), aber `refs/pull/1..5/head` auf GitHub tragen die
  alten Commits weiter — vollständig weg nur über ein neu angelegtes Repo
  oder GitHub Support. Und eine RFC1918-Adresse (`10.0.0.x`) steht noch in Testdaten und
  im Binary `gateway/chimera-tor-aarch64`.

## Phase „Echte Lücken" — Reihenfolge nach Wirkung je Aufwand (14.11.2026)

Aus dem Prüfbericht `docs/../shared` bzw. dem Plan
`shared/chimera/planung/2026-11-14-plan-echte-luecken.md` (Fassung 2). Die
Design-Seite ist eingetragen (Freigabe-Modus, Übergabe-Modi, Lebenszeichen,
Netzblick, Log-Tür, Status-Op). **Eins nach dem anderen, in dieser Folge:**

1. [ ] **Wächter im Sitzungsdienst** (8d): Messpaket nach jedem Turn
       (Token gegen das Fenster des bedienenden Modells, Bytes und Ladezeit
       der Ablage), Schwellen in `wahl.json`, Entscheidung in Rust.
       **Schwelle „schwer" messen** und ins Design eintragen.
2. [ ] **Übergabe in drei Modi** (8d): `zustand` (Vorgabe, 0 Tokens),
       `modell`, `hybrid` (Entwurf vorlegen, Modell ergänzt). Der Entwurf
       entsteht in Rust, die Modellergänzung in Python.
3. [ ] **`log_lesen`** (10e): Quellenliste, harte Grenzen, Schwärzung nach
       Mojo-Mustern; Anfrage auf eine fremde Unit muss abgelehnt werden.
4. [ ] **Netzblick** (DESIGN, Abschnitt „Netzblick"): erst ROADMAP-Punkt
       „Das Gateway ordnet ausgehende Ziele ein" (5n), dann passive Sicht
       (Vorgabe), aktive Prüfung als opt-in gegen eingetragene `host:port`.
       **Name noch offen** („LAN-Sicht" ist Arbeitstitel).
5. [ ] **Rückfrage beim Nutzer** (10s): der Fall, den die Regeln nicht
        entscheiden können, wird gefragt statt abgelehnt — Web oder
        Telegram-Knopf. Bis dahin gilt „abgelehnt".
6. [ ] **Schwärzung vor der Cloud** (DESIGN 985-1007): Muster von Mojo
        übernehmen, Rückübersetzung je Sitzung, auch in Werkzeugaufrufen und
        über Strom-Stückgrenzen.

---

## Phase „Web-Aufträge" — Eingabe, Dateien, Skills, Türen (14.11.2026 abends)

Auftrag smilez, nach dem Abend mit Verdichten und Telegram. **Eins nach dem
anderen**, Design steht in `docs/DESIGN.md` („Web-Oberfläche: Eingabe,
Dateien, Skills, Türen"):

1. [ ] **Markdown-Eingabefeld** im Chatfenster (Formen beim Tippen, Versand
       als Markdown, Vorschau in der Blase).
2. [ ] **Datei-Upload** per drag&drop und „+" (Text auslagern, PDF/DOCX zu
       Text, Bilder nur bei `image_input`), Ablage je Sitzung; **Kamera nur
       als Platzhalter**, der sagt, dass kein Modul angeschlossen ist.
3. [ ] **Türen stumm schalten** (Telegram-Schalter im Chatfenster):
       Eingang läuft weiter, Antwort geht nicht hinaus, Wiedereinschalten
       liefert den Rückstand nach.
4. [ ] **Skills-Reiter** im Web (system/user/agent getrennt, Voraussetzungen
       sichtbar, Schreibrecht je Herkunft).
5. [ ] **Skill-Creator als Werkzeuge** (`skill_neu`, `skill_pruefen`,
       `skill_loeschen`) — Code + Beschreibung, kein Prompt-Textfile; das
       Modell schreibt nur `agent`-Skills.

## Phase 0 — Blaupause ✅

Erledigt bis auf einen Punkt, der nicht am Rechner zu klären ist: die
**Whisplay-Revision (V2?)**. Das Board hat kein HAT-EEPROM, die Revision ist
nur physisch zu lesen (Aufdruck) — und zwar vor dem ersten Tastendruck, weil
auf V1 die Button-Leitung 5 V führt. Alles andere aus der Checkliste steht
gemessen in `docs/HARDWARE.md`, Abschnitt „Ergebnisse am chimera-pi".

---

## Phase Installer — Idempotenz, Abkopplung, Anzeige beim Update

Vorgaben smilez (2.11.): Der Installer fasst **nur an, was fehlt oder wegen
einer neuen Version aktualisiert werden muss**; er läuft nie in der SSH-Sitzung;
zram wird nicht angefasst, wenn es läuft.

- [ ] **Obergrenze für `numpy` (und Pillow) — nur bei einem echten Bruch.**
      Entschieden (smilez, 5.11.): immer die neueste kompatible Fassung, also
      keine Obergrenze auf Verdacht (DESIGN, Regel „Immer die neueste
      kompatible Fassung"). Der Installer frischt seit 5.11. bei jedem Lauf
      auf und rollt bei einem Bruch auf den gesicherten Stand zurück. Offen
      ist damit keine Entscheidung mehr, sondern nur der Anlass: Tritt ein
      Bruch auf, wird die Grenze gesetzt und der Fall hier vermerkt.

- [ ] **Das Gateway ordnet ausgehende Ziele ein** (DESIGN 5n; entschieden
      11.11., **Regel geschrieben und Stufen 1–5 gebaut 01.12.**). Erledigt:
      ein Urteil (`ziel.rs`), eigener DNS-Client (`dns.rs`), Stufe 4 im
      Abruf-Pfad, Umleitungen ohne stilles Folgen (`suche.rs`), Zielwache vor
      `git` (`github_git.rs`), Anbieter-Adressen (`ziel::basis_pruefen`,
      `deepseek`). **Offen:** (a) die Verbindung an die geprüfte Adresse binden
      — ureq bietet dafür keinen Resolver-Haken, das Fenster zwischen Prüfung
      und Verbindung bleibt also; (b) eine Suchquelle, die umleitet, wird
      abgewiesen statt verfolgt (bewusst: kein blindes Folgen, aber auch kein
      Nachziehen der neuen Adresse).

      **Erledigt und belegt:** `quota.rs` prüft die Anbieter-Adresse wie der
      Chat-Weg. Die frühere „Zielwache" vor `git` ist **entfernt** — sie prüfte
      den gebauten Host gegen sich selbst und war damit tautologisch (gemessen:
      entfernt, alle Tests grün). Bewacht wird jetzt die Tuer, die aus einer
      Einstellung kommt (`CHIMERA_GITHUB_API` über `ziel::basis_pruefen`).

## Phase Review 11.11. — offene Code-Befunde

Aus dem Code-Review vom 11.11. Erledigt und dort beschrieben (2.1 Oracle-Cache,
2.2 Reparatursperre, 2.3a Kontextfenster, 2.5 Sidecar-Namen, 2.9 sicheres
Schreiben) stehen im CHANGELOG. Mit dem neu gebauten Gateway-Binary
(`cba71db`) ist dieser Durchgang abgearbeitet.

**Nicht mitgezählt hat dieser Durchgang die Durchsicht vom 04.10.2026**
(`FINDINGS-notes.md`, Stand `fa983b9`). Sie ist am 29.11. gegen `beb6dc0`
nachgeprüft worden: **alle acht Befunde stehen noch**, unverändert an
derselben Stelle (`git log fa983b9..HEAD` zeigt für `safety.py` null und für
`preflight.py` einen reinen Doku-Commit). Deshalb steht sie hier einzeln und
nicht mehr hinter dem Satz „abgearbeitet":

**Stand 29.11.2026: alle acht abgearbeitet** — F4 (`b1aa488`), F1
(`55e8371`), F2/F3/F5/F6a–c. Jeder Punkt steht mit Beleg im
CHANGELOG. Was hier bleibt, ist die Lehre und nicht der Befund: Eine
Durchsicht, deren Ergebnis niemand in diese Datei einträgt, sieht nach einem
Jahr wie „nichts offen" aus — genau das war am 29.11. der Fall. Wer künftig
eine Durchsicht macht, trägt ihre Befunde **sofort** hier ein, mit Datum und
Commit.

- [ ] **Der Neustart-Thread ist unbewacht** (01.12.2026, Mutations-Sweep).
      `web::neustart_anfordern` startet einen Thread, der nach 1,5 s
      `process::exit(3)` ruft — systemd startet neu. Wird der Thread nicht
      gestartet, bleibt **kein Test** rot: die Wirkung ist der Prozess-Tod, und
      ein Test kann ihn nicht ausloesen, ohne den Runner zu toeten. Das ist
      kein vergessener Waechter, sondern ein nicht in-process pruefbarer.
      Zu tun: **Subprozess-Test** — das Gateway als eigenes Programm starten,
      den Neustart ausloesen, auf den neuen PID warten, Verbindung pruefen.
      Bis dahin: die Zusage steht im Code benannt, nicht als erledigt.

## Erledigt aus der 29.11.2026 — Oberfläche (nicht mehr offen)

Die Durchsicht der Reiter durch smilez ist **abgearbeitet**, jeder Punkt mit
Commit im CHANGELOG:

| Punkt | Commit |
|---|---|
| GitHub-Token sperrbar, Vollzugriff ohne festes Repository | `449f75c` |
| Reiter „Wahl" → „Modelle", Kette anlegen, Suchquellen | `fa30908` |
| RAM-Angabe mit und ohne RAM-Disk getrennt | `1598102` |
| Tailscale-Authkey aus einer Maske, verbinden ohne root | `1d487d0` |
| Dienst-Neustart je Dienst im Reiter Status | `794772b` |
| Status-Knopf beschriftet, rechts gebündelt, Tailnet im Klartext | `c9a9ff2`, `07961b3`, `b9a13db` |

**Zwei Lehren, die hier bleiben** (Befunde, keine Vorhaben):

- Der Neustart läuft über die **vorhandenen Sockets** der Dienste, nicht über
  eine eigene Brücke. Ich hatte zuerst eine Kapsel (eigenes Programm mit
  einkompilierter Liste, root-Einheit je Dienst) gebaut — smilez' Frage „reicht
  der Socket nicht?" war die bessere Lösung: kein neues Recht, keine neuen
  Einheiten. Die Kapsel ist auf Wunsch wieder entfernt (`d419f2a`).
  **Regel: erst nachsehen, welcher Weg schon da ist.**
- Ein Knopf im Reiter Status fehlte, weil der Vergleich `"DIENSTE"` gegen
  `"Dienste"` lief (die Großschreibung macht nur das CSS). Für `wahl.js` gab es
  einen JS-Test mit Gegenprobe, für `status.js` nicht — genau dort rutschte es
  durch. Jetzt gibt es ihn (`tests/js/status_knopf.mjs`, 8 ok,
  `gegenprobe_status_knopf.py` 4/4 rot).

## Phase ACP — Chimera als Agent für Editoren und IDEs (DESIGN: Regel „ACP“)

Pflicht-Schnittstelle (smilez, 2.11.). **Entschieden: Der ACP-Server wird gebaut,
mit einer Transportschicht, damit eine IDE das Gateway ansprechen kann.**
Recherche: `docs/research/ACP.md` und `docs/research/ACP-MCP.md`. Rust im
Gateway-Workspace (Regel „Rust, wo dauernd läuft“), eigene Tür.

- [ ] **ACP-Kern** — **Methoden und Prüfungen gebaut** (`rust/crates/acp`,
      17 Tests): `initialize` meldet Version 1 und nur vorhandene
      Fähigkeiten, `session/new` liefert eine ID, `session/prompt` gibt
      `stopReason` und schickt `session/update` als Meldung, `session/cancel`
      ist eine Meldung ohne Antwort, unbekannte Methoden und kaputte Zeilen
      werden zu Fehlerantworten mit dem richtigen Code. **Offen:** Anbindung
      an die Hauptsitzung (heute Trait `Agent` mit Attrappe), der Test gegen
      die Prüfwerkzeuge der Spezifikation (Seite „Testing") und das
      Einreihen eines zweiten Prompts während eines Zuges.
- [ ] **Transportschicht** — **Strom-Merkmal und stdio gebaut**
      (`Strom`, `Stdio`, `bedienen`; fünf Tests mit In-Memory-Strömen, unter
      anderem: eine kaputte Zeile beendet die Sitzung nicht). **Offen:** der
      Vermittler `chimera-gateway --acp-stdio` (der Prozess, den eine IDE startet),
      der Unix-Socket am Gateway und der gemeinsame Kern-Test über **alle**
      Transporte.
- [ ] **Tür am Gateway** mit Positivliste, Anmeldung und nur im LAN; Test, dass sie
      **Der Riegel steht** (01.12.): `acp_tor_offen()` und
      `chimera-gateway --acp-tor` setzen Regel 5j durch — ohne
      `CHIMERA_ACP_ERLAUBT` bleibt die Tür zu, und das ist messbar (4 Tests,
      Gegenprobe). **Stand 01.12.: stdio-Tür gebaut** (`--acp-stdio`, hängt am
      Riegel, `initialize` antwortet, Sitzungsmethoden benennen sich als
      fehlend). **Offen:** Socket-Einheit am Gateway, Anschluss an `Session`
      (echte Züge), stdio-Vermittlung für Editoren auf anderen Rechnern.
      ohne Positivliste zu bleibt.
- [ ] **In einer echten IDE belegen** (Zed, JetBrains oder Android Studio) und
      klären, wie ein eigener Agent dort ohne Registry eingetragen wird (in den
      gelesenen Quellen nicht beschrieben).
- [ ] **Display verleihbar** (entschieden 11.11., DESIGN „ACP" Punkt 10):
      Ein gekoppeltes Gerät spricht **das Display** desselben Servers an —
      vorhandene Moods zeigen, Status lesen. Eigene Kennung je Gerät, keine
      Werkzeuge, kein neues Gesicht. Dieselbe Fläche über MQTT
      (`displays/<name>/mood`).
- [ ] Später: Registry-Eintrag, Sitzungsliste und Modi; ein ACP-Client für
      Chimera (Chimera spricht mit anderen Agenten) — **nicht entschieden**,
      DESIGN sagt bisher „Chimera ist der Agent, nicht der Client“.

## Phase MQTT — Broker in Rust, verknüpft mit der Anzeige (DESIGN: Regel „MQTT“)

Vorgabe smilez (2.11.): Der MQTT-Broker ist **Rust** und mit der
**Whisplay-Steuerung** verknüpft: ein per MQTT gesendeter Aufruf löst einen
**vorgefertigten, gespeicherten Mood** sofort aus. Die StateMaschine aus
Quelle ist PaKaChi-SM (privat); sie dient als Vorbild, hier wird nachgebaut, nicht kopiert.

- [ ] **Quelle zu Ende lesen** (PaKaChi-SM, privat): StateMaschine, Nachrichten,
      Architektur; daraus ein Entwurf im DESIGN (Themen, Nachrichten,
      Zustände), der keine Namen aus dem privaten Projekt übernimmt.
- [ ] **Entscheidungen von smilez:** Themenaufbau, Anmeldung am Broker, ob auch
      Fremdgeräte (Sensoren) bedient werden, QoS, Antwortweg.
- [ ] **Speicher messen:** Ein Broker im Gateway (`MemoryMax=10M`, Pi mit 462 MB)
      gegen einen eigenen Prozess; erst die Zahl, dann die Form.
- [ ] **Broker in Rust** (MQTT 3.1.1, kleiner Umfang: verbinden, abonnieren,
      veröffentlichen), eigene Tür mit Positivliste; Härtung nach den Grundsätzen der Quelle
      (kein Platzhalter im Thema, Größengrenze, feste Namensmuster, `retain`
      verwerfen).
- [ ] **Verknüpfung mit der Anzeige:** Thema trägt einen Mood-Namen, der Broker
      ruft die Anzeige über das Gateway (`Face.set_by_name`); unbekannter Name
      lässt das Gesicht unverändert. Zustände der StateMaschine sind die von
      Chimera (`wartet`, `hoert`, `denkt`, `arbeitet`, `spricht`).
- [ ] **Moods bauen über MCP und ACP** (falls sinnvoll und machbar): Werkzeuge zum
      Anlegen von Gesichtern, Zubehör und Moods, mit Anmeldung und Prüfung
      (Regeln „Gesicht ist ein Paket“ und „Mood wird validiert“); abrufen über
      MQTT, **anlegen nie über ein offenes Thema**.
- [ ] **Am Pi belegen:** Mood per MQTT senden, Gesicht ändert sich; ungültiger
      Name ändert nichts; ohne Positivliste kommt nichts an.

## Betrieb — was am Gerät auffällt

- [ ] **Werkzeugaufrufe als ausklappbare Zeile im Web-Chat** (Auftrag smilez
      15.11.2026, DESIGN „Werkzeugaufrufe im Chat"): Zugeklappt nur der
      Werkzeugname, aufgeklappt Argumente, Ergebnis-Kurzfassung, Dauer und ob
      der Aufruf **nativ** oder als **Rückfall** lief. Zu bauen: (1) der
      Dienst meldet seine Werkzeugschritte (`Step(kind="tool", tool=…,
      detail=…)`) an das Gateway, (2) das Gateway legt sie je Sitzung ab und
      liefert sie über eine Route, (3) `chat.js` rendert die Liste in der
      Blase. Vorher gibt es in der Oberfläche nichts anzuzeigen — sie sieht
      nur den fertigen Antworttext.

- [ ] **Arbeit und Werkzeug sind zwei Zustände — und man sieht keinen davon**
      (Befund notes, 12.12.2026, am laufenden Dienst gemessen; Bestellung
      smilez: *„Work (Keyboard) und tool_use (Presslufthammer) sollten
      unterschiedliche Zustände sein … Work ist Dateien lesen, Dateien
      bearbeiten, Ordner erstellen, Dateien erstellen etc …, Tool_use sind
      skills, mcp, acp"*).
      **Ist-Zustand:** `STATE_MOODS["arbeitet"] = ("WORK", "CURIOUS")` —
      WORK trägt die **Tastatur**. Das Presslufthammer-Gesicht heißt `TOOLS`
      (`ear_muffs` + `jackhammer`) und wird von **keinem** Zustand benutzt.
      Gemessen im Protokoll (`/run/chimera/logs/productive/…`):
      `01:21:11,221 Zustand: arbeitet -> name=WORK` und `01:21:11,287
      Zustand: denkt -> name=THINKING` — **66 ms**, andere Paare 27/28/54 ms.
      Bei 0,45 s Überblendung ist das unsichtbar; die Mindeststandzeiten aus
      DESIGN „7a" gelten nur für **vom Agenten gesetzte** Ausdrücke, nicht für
      Systemzustände. Folge: am Panel steht bei Werkzeugarbeit faktisch immer
      nur „denkt".
      **Zu tun:** (1) zwei Zustände — `arbeitet` (Dateien lesen/schreiben,
      Ordner und Dateien anlegen) und `werkzeug` (Skills, MCP, ACP, externe
      Aufrufe) mit eigener Zuordnung in `STATE_MOODS`
      (`werkzeug` → `TOOLS`, Rückfall `WORK`, `CURIOUS`); (2) im Loop die
      Art des Werkzeugs kennen und den passenden Zustand melden; (3) eine
      **Mindeststandzeit für Systemzustände** (Vorschlag 1,5 s), sonst bleibt
      der Wechsel messbar unsichtbar.
- [ ] **Der Agent kann sein eigenes Zuhause nicht ansehen — und sucht deshalb
      im Kreis** (Befund notes, 12.12.2026, am laufenden Dienst gemessen).
      Sein `run_command` läuft unter dem Ausführer-Benutzer; `/home/chimera`
      ist `0700 chimera:chimera`. Im Protokoll: `ls -la /opt/chimera/config`
      → „Keine Berechtigung", `ls -la /home/chimera/chimera/data/arbeit/skills`
      → „nicht möglich", `ls -la /opt/chimera/state` → „Keine Berechtigung",
      Runde 14 bis 18, je ~75 s Modellzeit — ein Turn, der nur Pfade rät.
      `read_file`/`list_dir` funktionieren (sie laufen im Prozess mit den
      Dienst-Rechten), die Shell nicht. Folge: Chimera hat den Skill-Creator
      um 01:12:50 selbst geschrieben (`write_file skills/skill-creator/
      SKILL.md`, 4344 Byte) und danach behauptet, es gäbe ihn nicht.
      **Zu tun:** (1) dem Ausführer Leserecht auf `/home/chimera` geben —
      oder `ls`/`find` auf ein Werkzeug legen, das mit Dienst-Rechten liest;
      (2) ein Wächter im Loop, der mehrere gleiche Berechtigungs-Fehler
      hintereinander mit **benanntem Grund** beendet, statt 30 Runden
      (`MAX_UMLAEUFE`) zu verbrennen.
- [ ] **Der Agent baut sein Gesicht selbst** (Auftrag smilez 15.11.,
      DESIGN 3.3b „Nachtrag"): `mood_anlegen` existiert, **niemand ruft es
      auf**. Beim Dienststart prüfen, ob `moods.json` fehlt/leer ist → ein
      Auftrag ans Modell (eigener Kanal, höchstens fünf Ausdrücke), ablegen,
      Merker für einmalig. **Kern:** `STATE_MOODS` in `agent/face.py` muss
      selbst gebaute Namen annehmen, sonst baut der Agent Ausdrücke, die
      niemand zeigt. Offene Entscheidungen (Anzahl, Kanalname, Wiederholung
      nach Fehlschlag) stehen im DESIGN und werden **vor** dem Bau von
      smilez abgenommen.
- [ ] **Zwei Infoleisten à 13 px** (Auftrag smilez 15.11., DESIGN Regel
      „Anzeigefelder" „Nachtrag"): `StatusLine` kennt nur unten (`oben =
      hoehe - self.hoehe`), `app._try_zeile_und_led()` baut **eine** Leiste,
      das Gesicht rechnet `FACE_CY` gegen die volle Höhe. Zu tun: Design zu
      erst (Feldverteilung oben/unten), dann `seite: "oben"|"unten"`, zwei
      Leisten je 13 px, Gesichtsfläche gegen `H - 26`, und am Pi **ansehen**.
- [ ] **Ein Test der Rust-Suite ist flaky** (15.11.2026):
      `dienst::tests::verwaister_socket_wird_ersetzt` fällt im Gesamtlauf
      gelegentlich, einzeln grün — Race auf einem Socket-Pfad in `/tmp`.
      Nicht durch die Änderungen vom 15.11. verursacht, aber ein Test, der
      manchmal rot ist, erzieht dazu, Rot zu ignorieren. Zu tun: Ursache
      benennen (Reihenfolge von Binden/Aufräumen), nicht die Frist erhöhen.

### Aus dem Noisy-Recon (15.11.2026) — zwei Lücken, die dort offen sind

- [ ] **Ein hängender Zustand hat keine Frist.** Noisy prüft nur, ob Prozesse
      leben (`noisy_orchestrator.py:1475-1492`), nicht, ob noch **Daten**
      kommen: liefert die Audio-Engine `None`, kehrt `process_cycle` einfach
      zurück (`:1163-1165`) und der alte Mood bleibt unbegrenzt stehen. Bei
      Chimera ist die Lücke anders, aber vorhanden: `agent/loopguard.py`
      erkennt Werkzeug-Rekursion, nicht einen Zustand, der hängen bleibt
      (etwa `arbeitet` ohne Turn). Zu bauen: eine Frist auf den letzten
      Fortschritt der Agent-Schleife → `wartet` melden, statt den letzten
      Ausdruck zu zeigen.
- [ ] **Entscheidungsprotokoll nur bei Wechsel.** Noisy schreibt eine Zeile
      nur, wenn sich die Signatur (Zustand, Mood, Kandidat, Szene) ändert —
      das hielt 11 241 Zeilen in 4,5 h klein (`noisy_orchestrator.py:458-511`).
      Für Chimera billig und beim Debuggen des Mood-Wechsels sofort nützlich
      (heute steht je Wechsel nichts Zusammenhängendes im Journal).

## Phase Web-Einstellungen — Gesicht und Avatar im Browser (smilez, 15.11.2026)

Auftrag: *„schau dir die Logik sowie die webui Module zum Einstellen von
Gesichts Optionen und Avatar Optionen Haare etc. bei noisy an und passe sie für
chimera an und verbessere sie"*.

- [ ] **Ambiente-Fenster und -Abstände einstellbar** machen, sobald es die
      Einstellungsseite gibt (`agent/ambiente.py`: `FENSTER`,
      `MIN_ABSTAND_S`, `SPERRE_JE_AUSDRUCK_S`, `CHANCE` stehen als
      Konstanten).

## Phase Regelnamen — Nummern werden zu sprechenden Namen (DESIGN: Regel „Sprechende Namen“)

Alle 74 nummerierten Architekturregeln und die rund 460 Verweise darauf in
DESIGN, ROADMAP, CHANGELOG, Quelltext und Tests bekommen Namen, die sagen, worum
es geht („5n“ wird „Gateway“, „10r“ wird „Agent-Nutzer“ usw.).
Jede Umbenennung ist ein Satz Ersetzungen mit Prüfung, dass kein Verweis auf
einen alten Namen übrig bleibt.

- [ ] Die Namen für den Altbestand festlegen (eine Tabelle Nummer -> Name, von
      smilez abzunehmen), dann je Themenblock umbenennen: Anbieter und Gateway
      (5*), Anzeige (6*, 7*), Gedächtnis und Sitzung (8*), Installer (10*),
      Rest. Jeder umbenannte Eintrag verlässt die Altbestand-Liste des Tests.
- [ ] Die Verzeichnisse und Querverweise „Regel 5n“ usw. in Quelltext-Kommentaren
      folgen mit der Umbenennung.

## Phase 2 — Mischen und Variieren

**Ohne Hardware testbar.**

- [ ] `MAX_SHAPES` auf echter Hardware messen

## Phase 3 — Display und Renderer

Hardware ist vorhanden, also nicht blockiert.

- [ ] **Module `gamepi13/`** (DC25 RST27 BL19, 240×240, MADCTL 0x70,
      Pimoroni-Einschaltfolge, invertiert) und **`epd2in13b/`** (Treiber aus
      dem Gotchi-Fork, BUSY-Prüfung, Mindestabstand 120 s, reduziert+Akzent).
      Messung erst beim Kartentausch bzw. am E-Ink-Pi.
- [ ] **Dienst-Template `chimera@<typ>.service`** (ein Dienst je
      Anzeigeart, E-Paper braucht einen anderen Renderer) und
      `state/hardware.json` (erkannt, Zeit, Quelle; Soll/Ist-Abgleich für
      UPS). Bis dahin: ein `chimera.service`, Anzeige aus der Umgebung.
- [ ] **Boot-Abgleich weiter kürzen:** Schritt 40 startet Python für
      Erkennung, Profil und Ton getrennt (zusammen 4,5 s).
- [ ] **Anbieterausfall auf der LED?** Entscheiden, ob ein Gerät ohne
      Sprachmodell auch per LED warnt (`anbieter_weg`) oder nur in der
      Statuszeile — bei bewusstem Betrieb ohne Modell wäre Dauerblinken
      störend.
- [ ] **Akku in der Statuszeile** (DESIGN `docs/DESIGN.md`, Abschnitt „Renderer"), sobald die Akkuquelle
      (PiSugar / UPS HAT C) gebaut ist.
- [ ] **Audio-Prozess nutzt `chimera_mikro`** (DESIGN 5g), sobald er gebaut
      ist; bis dahin nimmt noch niemand darüber auf.
- [ ] **Teilübertragung des unteren Rands.** `panel.py` schreibt immer
      das ganze Bild. Wer nur die unteren 40 von 280 Zeilen überträgt,
      spart rund 14 % der teuersten Größe — SPI kostet 28,1 von 39,3 ms.
      Der Schalter `nur_zeile` ist vorgesehen, aber ohne Wirkung; das ist
      als bekannte Einschränkung vermerkt (Regel 10h).
- [ ] **Platz für gesichtsabhängige Einstellungen.** HATFaces' Format hat
      `[text_overlay]` je Charakter (an/aus, Stil). Solange es keine
      Gesichter gibt, ist der Haken leer — er wird in Phase 3b gefüllt.
> Das Modell dahinter steht in `DESIGN.md` als Architekturregel 7c/7d,
> die Herleitung in `../VERGLEICH-HATFACES.md`. Übernommen wurde das
> Modell, nicht der Code — dort gibt es keinen.
- [ ] **Anzeige an die Temperatur koppeln**, begründet mit der SPI-Messung

      HATFaces' Begründung trifft Chimeras eigene Zahl: *jede
      Pixeländerung ist eine SPI-Übertragung*. Wir haben gemessen, dass
      SPI 70 % kostet, aber keine Folge gezogen.

      - [ ] Drei Stufen (`ok`, `warn`, `critical`), Schwellen **für den
            Pi Zero 2 W selbst messen** — HATFaces' 62/67/75 °C gelten
            für den RK3566
      - [ ] Bei `warn` weniger Fläche neu zeichnen, bei `critical` nur
            noch die Statuszeile
      - [ ] Stille Degradation: Der Agent erfährt es nicht. **Das ist eine
            Entscheidung, keine Selbstverständlichkeit** — sie steht hier,
            damit sie nicht stillschweigend anders ausfällt
      - [ ] Schließt Befund B6 ab (`docs/PRUEFUNG-H4.md`): Die
            Temperaturkopplung hat nie funktioniert, die Schwellen sind
            also nie erprobt worden

## Phase 3b — Gesichter als Pakete, die das Modell selbst anlegen darf

**Ein Gesicht reicht nicht.** Das Sprachmodell soll ein eigenes Gesicht
erfinden und **ablegen** können — nicht nur einen Ausdruck für den
Augenblick erzeugen, sondern einen Charakter, der den Neustart übersteht
und wieder aufgerufen werden kann.

Vorbild: HATFaces `docs/konzept/04_Character_Plugin_Format.md`. Dessen
Leitsatz trifft genau das, was Chimeras Mood-Schema schon tut:

> Was du als Daten ausdrücken kannst, drück nicht als Code aus.

**Warum das kein Neubau ist.** Die Teile liegen bereits vor, sie sind nur
nicht verbunden:

| vorhanden | wofür |
|---|---|
| `mood/schema.py` | Vokabular als einzige Wahrheitsquelle; `EnumField` lässt unbekannte Werte ausdrücklich durch (»Was gezeichnet werden kann, darf auch erfunden werden«) |
| `mood/validate.py` | prüft Erfundenes gegen die Grenzen (Regel 2) |
| `mood/registry.py` | hält Moods, vergibt Nummern, `add(origin=…)`, `prune()`, `save()`/`load()` atomar |
| `agent/skills.py` | **das Discovery-Muster ist schon gebaut**: Verzeichnis-Scan, Kopfteil mit Metadaten, `Requires`-Prüfung, Unbrauchbares wird übersprungen statt zu stürzen |
| `mood/draw.py` | freie Formen für Werte, die kein fertiges Bauteil haben |

Was fehlt, ist die Schicht darüber: ein **Gesicht** ist mehr als ein Mood.
Es ist ein Bündel aus Moods, Vorgaben, Namen und Herkunft.

**Stand 14.11.2026:** Das Ablegen **eines einzelnen Ausdrucks** ist gebaut
(`src/chimera/mood/ablage.py`, Werkzeuge `mood_anlegen` / `mood_entfernen`,
DESIGN 3.3b) — der Agent kann einen Mood erfinden, prüfen lassen, speichern
und nach einem Neustart wieder aufrufen. Offen bleibt das **Paket**: Ordner,
`face.json`, `assets/`, Verdrängung der Suchpfade und alles, was unten mit
`gesicht_*` und `mood_in_gesicht_legen` beginnt.

- [ ] **Format festlegen — und zwar JSON, nicht TOML**

      HATFaces nimmt TOML mit Pydantic-Validierung. Für Chimera ist das
      die falsche Wahl, aus zwei Gründen, und beide sind nachprüfbar:
      Erstens schreibt hier **das Modell** die Datei, und Modelle erzeugen
      zuverlässig JSON — das ist das Format, in dem sie ohnehin antworten.
      Zweitens ist `json` in der Standardbibliothek; Pydantic wäre eine
      Abhängigkeit auf 512 MB, und `skills.py` hat aus genau diesem Grund
      schon auf einen YAML-Leser verzichtet.
      Validiert wird mit `mood/validate.py`, das es bereits gibt.

- [ ] **Verzeichnisaufbau**, nach dem Muster von `skills.py`

      ```
      faces/
        <name>/
          face.json          Pflicht: Name, Herkunft, Moods, Vorgaben
          README.md          optional, vom Modell geschrieben
          assets/            optional, vorgezeichnete Teile
      ```

      Suchpfade in Vorrangfolge, wie bei den Skills:
      `$CHIMERA_FACES` → `./faces/` → `~/.config/chimera/faces/` →
      `/usr/local/share/chimera/faces/`. **Verdrängung wird protokolliert**
      — sonst rätselt man, warum die Systemfassung die eigene überschreibt.

- [ ] **Der Agent bekommt Werkzeuge dafür** (heute kann er Ausdrücke
      setzen, aber nichts ablegen)

      - [ ] `gesicht_anlegen(name, beschreibung)` — validiert, schreibt
            atomar, lädt nach
      - [ ] `gesicht_wechseln(name)`
      - [ ] `gesicht_liste()` / `gesicht_beschreiben(name)`
      - [ ] `mood_in_gesicht_legen(gesicht, name, felder)`

- [ ] **Grenzen, die das Modell nicht überschreiten darf**

      Das ist der Teil, den HATFaces nicht braucht (dort schreibt ein
      Mensch die Manifeste) und Chimera sehr wohl:

      - [ ] **Obergrenze für Anzahl und Größe.** `registry.py` hat
            `capacity` und `prune()` — das muss für Gesichter genauso
            gelten, sonst füllt ein Modell in einer Schleife die SD-Karte
      - [ ] **Nur unterhalb des Gesichterverzeichnisses schreiben.** Ein
            Name wie `../../etc/` darf nicht durchkommen; Pfadprüfung vor
            dem Schreiben, nicht danach
      - [ ] **Kein Python in einem Gesicht.** HATFaces erlaubt
            `behaviors.py` je Charakter. Hier ist das ausgeschlossen:
            Ein Modell, das ausführbaren Code ablegt, den ein Dauerdienst
            lädt, ist eine Fernausführung mit Extraschritten
            (Regeln 5f, 5j)
      - [ ] **Eingebautes ist geschützt.** `Entry.protected` gibt es
            schon; ein generiertes Gesicht darf ein mitgeliefertes nicht
            überschreiben
      - [ ] **Herkunft wird festgehalten** (`origin`: mitgeliefert,
            generiert, von Hand). Ohne das ist später nicht
            unterscheidbar, was das Modell erfunden hat

- [ ] **Was NICHT übernommen wird** — mit Grund, damit es nicht später
      „vergessen" heißt:

      - Fünf Suchpfade wie bei HATFaces → vier genügen, der fünfte war für
        Distributionspakete gedacht, die es hier nicht gibt
      - `[compatibility]`-Abschnitt mit SemVer-Bereichen → Chimera hat ein
        Panel und eine Auflösung; ein Gesicht, das 320×240 verlangt, ist
        ein Problem, das es hier nicht gibt
      - Live-Nachladen ohne Neustart → nett, aber der Renderer hält den
        Bildspeicher (Regel 7). Nachladen heißt hier: nächster Bildlauf
        liest neu, kein Austausch im laufenden Zeichnen

> **Der Weg zum fertigen Gerät steht in `docs/HYBRID-PLAN.md`** (Stufen
> H1–H8). Was von openclawgotchi und OpenMinis übernommen wird und was
> nicht, steht in `docs/HERKUNFT.md`. Die Phasen hier bleiben als
> Feingliederung.

## Phase 4 — Agent-Kopplung

- [ ] openclawgotchi-Basis übernehmen (Skills, Memory, LLM, Telegram) —
      Auswahl in `docs/HERKUNFT.md`, Abschnitt „Übernehmen", **Sicherheitsschicht des
      `execute_bash` unverändert mitnehmen**
- [ ] Alten Display-Layer entfernen (Architekturregel 7)
- [ ] Renderer als Dauer-Thread, Zustandsübergabe über Shared Memory
- [ ] `skills/mood/SKILL.md` (Architekturregel 8)
- [ ] Agent-Zustände auf Moods abbilden (denkt, spricht, hört zu)

### E-Ink-Ausgabe auf Whisplay umbiegen

Die Steuerbefehle bleiben, nur das Ziel wechselt (`docs/DESIGN.md`, Abschnitt „Was von openclawgotchi bleibt").

- [ ] `FACE:` auf Mood-Datensätze statt Emoticons legen; generierte Moods
      zulassen
- [ ] `DISPLAY:` auf die Statuszeile legen
- [ ] `SAY:` auf Sprechblase **und** Sprachausgabe legen
- [ ] Ghosting-Behandlung und Vollbild-Auffrischung ersatzlos entfernen
- [ ] Die 10 alten Emoticon-Moods als Startbestand abbilden, damit
      bestehende Skills unverändert laufen

## Phase 4b — Provider-Schicht

Kann parallel zu Phase 4 laufen; berührt den Renderer nicht.

- [ ] Auffrischen der Abo-Marke vor Ablauf, mit Koordinator
- [ ] Werkzeugschleife aus openclawgotchi anschließen
- [ ] **Anthropic-Connector mit Abo-Anmeldung** nach dem Muster von
      OpenMinis PR #407 (Architekturregel 5b)
- [ ] Client-Kennung **zur Laufzeit ermitteln**, nie einkompilieren;
      Rückfallwert und Cache, Auffrischung bei Prozessstart
- [ ] Test: veraltete Kennung muss erkannt werden (mit Gegenprobe)
- [ ] **Ollama als eigenständiger Connector** (Architekturregel 5c), nicht
      als LiteLLM-Sonderfall
- [ ] LiteLLM-Connector aus openclawgotchi übernehmen (weitere Anbieter)
- [ ] Aufgabenzuordnung konfigurierbar: Gespräch → Anthropic,
      Mood-Erfindung und Zusammenfassen → Ollama
- [ ] Aus dem eigenen Fork übernehmen (Ideen, nicht Code —
      `docs/DESIGN.md`, „Sprachmodelle: Provider-Schicht"): Platzhalter-Adresse
      als „nicht gesetzt" behandeln statt Verbindungsfehler, Installer fragt
      die Ollama-Adresse ab. (`/model` und die gespeicherte Wahl sind seit
      12.11. gebaut — siehe CHANGELOG.)
- [ ] Fehlender Schlüssel ⇒ Connector meldet sich als nicht verfügbar,
      kein Startabbruch
- [ ] `.env.example` mit Platzhaltern für alle Anbieter

## Phase 4d — Gateway in Rust (DESIGN „Gateway: der eine Weg nach draußen", Regel 14)

Löst `provider/` und `bot/` im Dienst ab. Jede Stufe für sich lauffähig.

- [ ] **Ein Kanal, eine Hauptsitzung** (DESIGN 5s) — Sitzungs-Socket, Ereignisstrom, Telegram-Tür im Gateway, Umleitung auf `haupt` und Sitzungsablage mit Wechsel (`wechseln`, `sitzungen`, `lesen`) laufen. Offen: Auslöser für den Wechsel (Wächter, 8d), Python-Telegram im Dienst entfernen, Klingel (Briefkasten, 5o) als Tür mit `ref`.
- [ ] **Web-Oberfläche als Modul-Plattform** (5m), **vor** den weiteren
      Anbietern, damit alles per Oberfläche einstellbar ist.
      Fertig und im Changelog: Rahmen (Anmeldung mit Passwort-Hash, Menü,
      Router, Modul-Erkennung mit eingebauten und nachgelegten Modulen), die
      Module Chat, Status und Ollama, die Rechteliste mit `--module-neu` und
      `--module-pruefen`, das Web-Passwort aus dem Installer und die
      LAN-Begrenzung der Oberfläche. Offen:
      - **Datenschicht im Gateway:** Katalog füllen (Abfrage + `fehlt_seit`),
        Neustart des Gateways nach Schlüsseländerung, Umzug von
        Telegram-Token und Passwort-Hash aus der `.env` nach
        `config/geheim/` (`migrate_from`), Rechte
        `anbieter-lesen`/`anbieter-schreiben`.
      - **Reihenfolge** (Wahl über Anbieter hinweg).
      - **Einstellungen:** Passwort ändern, Werksreset mit Satz am Display,
        Telegram, Sprache.
      - **Anbieter Anthropic** (Schlüssel, danach Abo).
- [ ] **Status-Sonden ergänzen:** CPU-Zeit und Speicher je Dienst (`cpu.stat` je Cgroup, RSS aus `/proc/<pid>`), Netz (Durchsatz), Verlauf der Werte.
- [ ] **Weitere Anbieter im Gateway:** Anthropic-Schlüssel, Anthropic-Abo
      nach PR #407 (Regel 5b, Fassung für das Gateway: Registry-Version,
      nur vorwärts, ein Header-Satz für Token- und Chat-Weg). Zeitgrenzen
      (5 s Verbindung / 300 s Aufruf) gelten schon für Ollama. Dazu 5q: Cache-Marken je Adapter, `Reply.cache`,
      Byte-Test mit Gegenprobe; Anthropic-TTL am Gerät nachmessen.
- [ ] **Sperre fuer den Agent-Dienst — gebaut und am Pi belegt** (11.11.).
      **Am chimera-pi gemessen (`a2a7189`):** `chimera.service` traegt
      `IPAddressDeny=::/0 0.0.0.0/0`; sie laedt nur `dienst.env` und
      `anzeige.env`, nicht mehr die `.env`; die `.env` gehoert
      `root:chimera-gateway` (640); in der Umgebung des Dienstes stehen keine
      Schluesselnamen mehr (`ANTHROPIC_*`, `CHIMERA_TELEGRAM_*`,
      `OLLAMA_API_BASE` sind weg); der Unix-Socket zum Gateway antwortet
      (`status`); der Dienst haelt keine TCP-Sockets; 12 Module ohne Fehler,
      `NRestarts=0`, beide Dienste aktiv, Abgleich „entspricht der Quelle".
      **Beobachtung, nicht Befund:** Der Dienst meldet „Kein Sprachmodell
      erreichbar". Ursache ist der Ollama-Server: Der Pi erreicht
      `<LAN>:11434` auch **als root ohne jede Sperre** nicht
      (Zeitueberschreitung). `dienst.env` ist auf diesem Geraet leer, weil
      `OLLAMA_MODEL` in der `.env` leer ist (kein Geheimnis, nichts zu
      uebernehmen).
      **Offen:** `IPAddressAllow` ist leer — der Dienst kommt auch nicht an
      die Web-Oberflaeche (`127.0.0.1:8080`); gewollt, aber beim naechsten
      Bedarf pruefen. Und: Claude im Dienst ist bis Schritt 3 des Plans weg
      (Folge der Reihenfolge, so entschieden).
- [ ] **Tore am Gateway** (DESIGN 5n, „Die Tore“; smilez, 10.11.: alle
      Tore liegen am Gateway): **Schwärzung vor der Cloud** (Muster und
      Nutzerliste, stabile Platzhalter je Sitzung, Rückübersetzung auch in
      Werkzeugaufrufen und über Stückgrenzen eines Stroms; nur
      Cloud-Anbieter), **Positivliste der Ziele für `web_abruf`** (mit den
      Web-Werkzeugen aus 5r), **Rückfrage beim Nutzer** (Weg wie 10s; wann
      sie auslöst, ist festzulegen). Jedes Tor mit Gegenprobe.
- [ ] **Die Wahl über die anderen Türen** (Folge von „Modellwahl im Chat",
  gebaut 14.11.): Im WebGUI sind Anbieter, Modell und Denkstufe wählbar;
  seit 14.11. liegt die Wahl in `wahl.json` (`anbieter`/`modell`/`denken`),
  wird beim Öffnen angezeigt und von **Telegram** (`/modell
  <anbieter>/<modell> [stufe]`, `/modell` zeigt sie, `/modell aus` löscht)
  mitgesetzt und mit jeder Frage mitgeschickt. Seit 14.11. nimmt auch die
  **CLI** sie: `--anbieter`, `--modell`, `--denken` schreiben in dieselbe
  `wahl.json` (leerer Wert löscht), jede Frage der Terminal-Tür liest sie
  mit; ein abgelehnter Wert endet mit 2, statt still ohne Wahl zu laufen.
  Offen: **Voice** danach, und ein Lauf der
  Telegram-Tür gegen den echten Bot (in der Sandkastenumgebung nur als
  Einheitstest geprüft). **`access`/`cost` je Anbieter** sind seit 14.11.
  getrennt (`provider/gateway.py`, `TYP_KLASSEN`: Ollama lokal/kostenlos,
  DeepSeek Schlüssel/abgerechnet, unbekannter Typ abgerechnet); offen bleibt
  nur **Modell und Anbieter in der Statuszeile**.
  Am Gate steht die Wahl schon: `op: modelle_auswahl` und
  `/api/chat/auswahl` nennen je Modell die **belegten** Denkstufen.

- [ ] **Anmeldung ohne Zertifikate-Gefrickel** (Entscheidung smilez,
  14.11.: „das ist alles zu kompliziert, das muss ein Dau-User
  hinbekommen" — Passkeys/TLS **vertagt**, erst nur Passwort über HTTP).
  **Die Sperre ist technisch, nicht Geschmack:** WebAuthn gibt es im Browser
  nur im sicheren Kontext (`https://`, `http://localhost`, `file://` — MDN,
  geprüft 14.11.). Über `http://<LAN-IP>:8080` existiert
  `navigator.credentials` nicht. Gemessen am Pi: Tailscale läuft (1.104.7),
  aber der Tailnet-Name ist `home.arpa`; `tailscale cert` antwortet
  „your Tailscale account does not support getting TLS certs". Drei Wege
  wurden durchgerechnet und **alle für zu aufwendig erklärt**:
  (a) Tailscale auf `ts.net` umstellen + `tailscale serve` (echtes
  Zertifikat, kein Import — aber Tailnet-weite Einstellung),
  (b) eigene CA + stunnel (Import auf jedem Gerät),
  (c) `ssh -L` auf `localhost` (Passkey nur im Tunnel).
  **Offen ist die Frage, nicht der Weg:** Was ist für einen Endnutzer
  wirklich einfach? Kandidaten: Zertifikat automatisch erzeugen und mit
  **einer** Seite „installieren" (QR je Gerät), mDNS-Name + lokale CA, die
  der Installer einmal einrichtet, oder die Oberfläche nur lokal am Gerät
  (Display/Tasten) statt im Netz. Erst entscheiden, dann bauen — ein
  Passkey-Knopf auf HTTP wäre eine Attrappe.
- [ ] **Passwort in der Oberfläche zurücksetzen** (Wunsch smilez 14.11.:
  „zurücksetzen nur vorbereiten, bauen wir später"): heute nur auf dem Gerät
  (`sudo /opt/chimera/bin/web-passwort`), und die Login-Seite sagt das.
  Offen: ein Weg aus der Oberfläche selbst — nur wer angemeldet ist, oder
  mit Bestätigung am Gerät (Taste/Display). Bewusst nicht gebaut: Ein
  Selbstbedienungs-Reset ohne zweiten Faktor wäre ein Loch.
- [ ] **Guthaben je Anbieter — Restarbeiten** (gebaut 13.11., siehe
  `docs/DESIGN.md`, „Guthaben je Anbieter"): Das Gateway fragt den Anbieter
  (`quota_lesen`, Ablage `state/quota/<id>.json`), Mo­dul „Konten" im Web,
  natives Agenten-Werkzeug `guthaben` (für PTT/TTS brauchbar formuliert).
  **Offen:**
  - **Claude-Abo (OAuth):** aktiv `GET /api/oauth/usage` mit Beta-Header
    `oauth-2025-04-20`, passiv die `anthropic-ratelimit-unified-*`-Header
    jeder Antwort. Beides fehlt, weil es in chimera noch **keine**
    Abo-Anmeldung gibt (Typ `anthropic` wird vom Chat-Weg nicht bedient).
    Herkunft dann „Dashboard-API / beobachtet", nie „offiziell".
  - **Anthropic mit API-Schlüssel** bleibt bewusst ohne Zahl (Admin-Key
    nötig, Link zur Abrechnung) — das ist fertig, nicht offen.
  - Weitere Adapter (OpenAI, OpenRouter …) erst, wenn ein Anbieter
    eingetragen wird, der eine Guthaben-API hat; `art_von()` ist der Ort.
- [ ] **Kosten aus Token × Preis** (Entscheidung smilez 13.11.: „beides").
  Je Aufruf einen Datensatz (Zeit, Anbieter, `model_raw` **und**
  `model_billed` nach Alias-Abbildung, `prompt_cache_hit_tokens`,
  `prompt_cache_miss_tokens`, `completion_tokens`, `reasoning_tokens`,
  HTTP-Status, `peak`-Flag, `price_version`), Summen je Modell/Tag. Preise
  als **versionierte Datei mit Stand-Datum** aus dem models.dev-Katalog
  (`src/android/app/src/main/assets/models-dev-api.json` im OpenMinis-Repo;
  DeepSeek, Anthropic inkl. `cache_read`/`cache_write`). Rechnen in
  Ganzzahl-Mikro-USD, Peak-Fenster DeepSeek 01–04 und 06–10 UTC Mo–Fr.
  Streaming ohne Usage ⇒ als „ohne Usage" zählen, nicht 0 buchen.

- [ ] **Lip-Sync aus aiavatar-pi** (Prüfbericht `docs/FREMDCODE.md`):
  `lipsync.py` (Apache-2.0, 246 Zeilen) plus RMS/Spektralcentroid aus
  `display/base.py` übernehmen, fünf Mundformen mit selbstlernenden
  Schwellen; Herkunft im Dateikopf nennen, Lizenz beilegen.

- [ ] **Ton bei offener Rückfrage** (smilez, 13.11.; der eigentliche Zweck des
      Tons): Wartet das Gerät auf eine **Antwort des Nutzers** (Rückfrage nach
      DESIGN 5n, „Rückfrage beim Nutzer"), soll es klingeln — wiederholt, bis
      geantwortet ist. Der Weg dafür steht schon: `Erinnerung` +
      `freigabe_erinnerung.klingeln` im Dienst (gebaut 13.11.), heute nur an
      offene **Freigaben** gehängt, und dort **opt-in, Vorgabe aus**. Offen:
      (a) wo der Dienst eine offene Rückfrage erfährt (Op am Gateway oder
      eigener Zustand), (b) ein Ton statt einer je Rückfrage, (c) die
      Freigabe-Erinnerung darauf umhängen oder beide Quellen in denselben
      Takt nehmen. **Erst wenn es die Rückfrage gibt** — ein Ton ohne Anlass
      wäre nur Lärm.

- [ ] **Ollama im Gateway ganz abfragen** (5n, 5k): `/api/ps` (geladen,
      VRAM, Ablauf), die Zeiten aus der Antwort (`load_duration`,
      `total_duration`, `eval_duration`), `keep_alive` und Vorladen des
      gewählten Modells; Anzeige „geladen / kalt“ und letzte Antwortzeit je
      Modell im Ollama-Modul. Der Dienst fragt dafür das Gateway, nicht den
      Server.
- [ ] **Netz-Werkzeuge und Werkzeugschalter** (Regel „Aufrufe, nicht Text“;
      was fertig ist, steht im CHANGELOG):
      - `web_abruf` am Gateway — braucht zuerst eine Positivliste erlaubter
        Ziele, sonst verletzt es 5n („nie eine beliebige URL“).
      - Suchquellen mit Nutzer-Schlüssel: Tavily, Exa; Brave nur ohne
        Platten-Cache. Auf dem Pi läuft keine eigene Instanz (462 MB RAM,
        159 MB frei) — `ddg` ist dort der Weg ohne Infrastruktur.
      - Anthropic-Serialisierer für das neutrale Werkzeugformat — kommt mit
        dem Claude-Weg ins Gateway (5n), nicht vorher.
      - Grenzen: je Runde 3 Aufrufe sind gebaut; **offen** sind die 8 je Turn,
        das Kürzen des Ergebnisses auf 4000 Zeichen und die Loop-Erkennung
        bei dreimal gleichem Aufruf (Vorbild: der Fork).
- [ ] **Der Dienst verliert sein Netz** (5n): Er ruft heute Ollama und
      Anthropic noch selbst über `urllib` auf (`IPAddressDeny` ist leer);
      der Weg über das Gateway ist nur ein zusätzlicher Pfad, `discover()`
      scannt selbst. `provider/` und `bot/telegram.py` **bleiben** (smilez,
      10.11.: sie werden benötigt), gehen aber selbst durch das Gateway:
      `urllib` und `discover()` fallen weg, der Transport ist der Socket.
      Reihenfolge siehe „Sperre fuer den Agent-Dienst“.
- [ ] **Schritt 55 — gebaut** (smilez, 10.11.; DESIGN Regel 14): Das Binary
      liegt in `gateway/` im Repo (`chimera-gateway-aarch64`, daneben `.sha256`
      und `.stand`); Schritt 55 nimmt es aus dem Startbaum, prüft Prüfsumme,
      Architektur, Laufprobe und Version und legt es ab. Kein Netz, kein
      Commit, kein Prerelease. Ist `rust/` neuer als das Binary, wird das
      gemeldet (kein Befund). Tests: `test-rust.sh` 77 Prüfungen,
      `counter-check-rust.sh` 13 Mutationen. **Prerelease abgeschaltet**
      (smilez, 11.11.): gebaut und geprüft wird bei jeder Rust-Änderung,
      veröffentlicht nur auf Wunsch (`workflow_dispatch` mit
      `prerelease: true`). **Offen:** ein zweiter Architektur-Eintrag
      (`armv7`), falls ein Board ihn braucht.
- [ ] **Installer: Sitzungs-Socket nach einem Lauf:** `chimera-sitzung.socket`
      blieb nach einem Lauf von Schritt 99 inaktiv („Socket service already
      active, refusing“), der Dienst lief ohne Sitzungs-Socket weiter. Der
      Nachweis von Schritt 99 muss den Zustand beider Sockets prüfen, nicht
      nur den des Gateway-Sockets.
- [ ] **Websuche bei den Anbietern** (5r): Anthropic serverseitig
      (`web_search_20250305`), dann OpenRouter (`openrouter:web_search`).
      Die Suchquellen mit Nutzer-Schlüssel stehen beim Faden „Netz-Werkzeuge
      und Werkzeugschalter“.
- [ ] **Netzsuche** (5k): Selbsteintrag steht, Telegram `/suche` ist gebaut
      (12.11.); offen: Knopf „Jetzt suchen“ im Ollama-Modul und Installer
      Schritt 50.
- [ ] **Speicher am Pi** (10q): `MemoryMax=` wirkt nicht
      (`cgroup_disable=memory`); der Installer meldet das, und das Gateway
      begrenzt sich selbst (`VmRSS` prüfen, bei Überschreiten sauber
      beenden). Installermodul `26-boot` mit Sicherung und `--dry-run`:
      CMA 64 auf 16 MB gemessen: +21 MB verfügbar (Modul `26-boot`, Phase Mojo);
      `cgroup_enable=memory` bleibt aus (kostet etwa 9 MB, bringt keinen RAM).
      Journal im RAM begrenzen.
- [ ] **Gedächtnis ohne Modellaufruf** (8c, entschieden 11.11.): Monats- und
      Jahresordner statt Verdichtung; Wegweiser-Datei je Monat und Jahr mit
      Sprungmarken (`## JJJJ-Www (TT.MM.–TT.MM.)`, je Tag Datum und
      Überschriften), erzeugt **im Harness** (Überschriften, Zeitstempel,
      offene Punkte, `Entscheidung:`) — keine Tokens, nichts erfunden. Im
      Kontext steht die aktuelle Woche; ältere Einträge holt `erinnern`.
- [ ] **Gedächtnis-Verdichtung in Blöcken** (8d, Verlauf): lange Verläufe an
      Nachrichtengrenzen teilen, je Block zusammenfassen, zusammenführen; feste
      Briefstruktur (Ziel, Kontext, Stand, nächste Schritte, offene Fragen);
      auch für die Übergabe beim Wechsel der Hauptsitzung (5s). **Nur hier**
      ist ein Modell beteiligt.
- [ ] **DeepSeek** als Anbietermodul über die API (OpenAI-kompatibel). Eine
      Browser-Brücke zur Weboberfläche ist nicht beschlossen: Sie bräuchte
      einen Browser auf einem anderen Rechner im LAN (der Pi hat 462 MB RAM)
      und liegt in einem Bereich der Nutzungsbedingungen, der nicht
      eindeutig ist.
- [ ] **`wahl.json`** mit bevorzugter Liste (5h): Datei, Auflösung und
      `/model` in Telegram stehen; das Modul `wahl` zeigt die Kette und
      schaltet den Strom, sortiert und kürzt sie (12.11.), die
      Kommandozeile kann `--wahl` und `--wahl-stream`. **Offen:** `/suche`
      in Telegram, und ein Weg, einen Verweis in der Oberfläche **neu
      anzulegen** (heute nur über `/model` und das Ollama-Modul).
- [ ] **Ein Verweis, ein Abgleich** (5h, gefunden 12.11. am Gerät): Die
      Netzsuche legt den Anbieter als `ollama-<host>` an, der Dienst fragt
      ihn als `ollama`. `dienst::katalog_fuer` gleicht deshalb über die
      Adresse ab — `daten::wahl_aufloesen` und `bevorzugt` tun das **nicht**.
      Folge am Gerät: `--wahl` meldete „Anbieter \"ollama\" fehlt" und
      „keine brauchbare Kette", obwohl der Chat über denselben Abgleich
      funktionierte; die Nutzerwahl galt stillschweigend nicht (es galt das
      erste Modell mit `tools`). Vorläufig von Hand gerichtet
      (`ollama-192-168-178-100/qwen2.5:14b`), danach: Chat ohne
      Modellangabe → `qwen2.5:14b`, 5,6 s. Zu entscheiden ist, ob die
      Abgleichsregel in **eine** Funktion zieht oder ob die Id stabil wird
      (die Id trägt die Adresse und ändert sich mit dem Netz).
- [ ] **CLI** als Socket-Client, ohne eigene Anzeige.
- [ ] HTTPS als Opt-in: Reverse-Proxy dokumentieren, selbstsigniertes
      Zertifikat für alle ohne Proxy.
- [ ] Rückbau-Gegenstücke (10l) und `migrate_from()` (`.env` von
      root:chimera auf root:chimera-gateway).
- [ ] **Telegram: Aufgaben teilen.** Das Gateway holt schon selbst ab
      (`telegram.rs`: Abholen, Positivliste, Weitergabe an die Sitzung),
      `bot/telegram.py` holt ebenfalls selbst ab (`getUpdates` über
      `urllib`). `bot/telegram.py` bleibt (smilez, 10.11.) — festlegen, was
      es behält, wenn das Netz beim Gateway liegt; zwei Abholer je Token
      schließt Telegram aus (409).
- [ ] Später, eigener Entwurf: Renderer und Paneltreiber in Rust (Regel 14,
      Stufe 2).

## Phase Mojo — Dienste starten zuverlässig und melden Fehler laut (DESIGN: Regel „Mojo“)

Recherche: `docs/research/MOJO.md`. Rust im Gateway (Regel 14), Installer
daneben. Jede Stufe für sich lauffähig, am Pi mit einer echten Störung belegt.

- [ ] **`chimera-gateway --mojo [--miracle] [--json]`:** Befund, Schwere, Stufe,
      `impl Pruefung` plus Zeile in `pruefungen()`, Nachprüfung nach jeder
      Reparatur, `unreparierbar` bei wiederkehrendem Code, Sperre gegen zwei
      gleichzeitige Reparaturen, Schwärzung der Ausgabe, Befunddatei
      `state/mojo-letzter.json`.
- [ ] **Erste Prüfungen:** Dienste, beide Sockets (Reparatur „Socket
      nachziehen“), Hardware-Erkennung, Protokoll auf der Karte, Speicher,
      Anbieter (Gateway, Ollama erreichbar, Modell gewählt).
- [ ] **Meldeunit und Zeitgeber:** `chimera-mojo@.service` per `OnFailure=`
      an `chimera`, `chimera-gateway`, `chimera-hardware` (trennt Zwischenfehler
      von der Aufgabe), `chimera-mojo.timer` (Boot, stündlich).
- [ ] **Laut:** Journal `<3>`, Zeile auf der Karte, LED und Statuszeile (die
      LED-Schnittstelle liegt heute im Dienst; fällt der Dienst aus, muss die
      Meldeunit sie setzen), Anzeige im Status-Modul.
- [ ] **Installer:** neues Modul `27-mojo` (Units, Drop-ins, Timer), mit
      `--dry-run`, Sicherung, Manifest und Rückbau; dazu Modul `26-boot` mit dem
      CMA-Overlay (`dtoverlay=cma,cma-size=…`, Schalter `CHIMERA_CMA_MB`,
      Sicherung von `config.txt`, Neustart mit Messung davor und danach; am Pi
      gemessen +21 MB verfügbar).
- [ ] **`chimera-hardware.service`:** Verhalten bei Fehlschlag klären
      (`Restart=` bei `oneshot` messen), damit ein gescheiterter Boot-Schritt
      den Dienst nicht stumm ohne Hardware starten lässt.
- [ ] **Fehlende Python-Pakete nachladen** (Stufe 2): gebaut mit Tests und
      Gegenprobe; am Pi noch nicht mit einem echten fehlenden Paket belegt
      (Installer läuft dazu über `systemd-run`, weil die Mojo-Unit nur nach
      `state/` schreibt).
- [ ] Später: Reparaturpläne mit Prüfsumme und Klasse (mit Regel 5v),
      Reparaturen der Stufen 2 und 3 auf Wunsch über die Oberfläche, Meldung
      über Telegram.

## Phase 4e — Briefkasten, Sitzung, Gedächtnis, Root (DESIGN 5o, 5p, 8c, 8d, 10s)

Rust-Teile im selben Cargo-Workspace wie das Gateway (Regel 14).

- [ ] **Briefkasten** `chimera-post` (Rust): woa-l-Protokoll (MCP über
      HTTP), eigener Port am Gateway, Token als sha256, Quittung erst nach
      dem Turn. Kanal `briefkasten` im Dienst, gesperrt für Root und
      Konfiguration (5p).
- [ ] **Sitzungsablage in Rust** (`chimera-sitzung`): Die Ablage läuft
      bereits als Python-Modul `chimera.ablage` (`verlauf.jsonl`, Wechsel
      aktiv/alt, Archiv, Löschen nach 3 Tagen nach geprüftem Auspacken,
      Verdichtung ohne Verlust im Protokoll). Umzug nach Rust (Regel 14)
      hinter derselben Schnittstelle; Werkzeug `nachlesen` für den Agenten.
- [ ] Wächter im Sitzungsdienst — **geplant in Phase „Echte Lücken", Punkt 6**.
- [ ] Verdichten neu: Zusammenfassung mit Verweis, offene Punkte
      wörtlich. `_compact()` in `agent/loop.py` entfällt. — **gebaut
      14.11.2026** (CHANGELOG), hier nur noch der Umzug nach Rust offen.
- [ ] **Gedächtnis** Tag → Monat → Jahr → `memory.md`, Quellen bleiben,
      Vollständigkeitsprüfung (Rust) gegen Marker.
- [ ] **`chimera-hand`** (Rust, root): Freigabe nur durch den Nutzer per
      Telegram-Knopf oder Web, mit Dauer, Protokoll, Bilanz.
- [ ] Rückbau-Gegenstücke (10l) für Nutzer `chimera-post`, Units, Sockets.

## Phase 4f — Persönlichkeit und Selbstentwicklung (DESIGN 8e–8h)

Reihenfolge (smilez, 10.11.): nach der Sicherheitsarbeit aus Phase 4d und 6 —
eins nach dem anderen. Stand im Code (10.11. nachgesehen): Es gibt
`GRUNDLAGEN.md` (`agent/memory.py`) und den festen `SYSTEM_TEMPLATE`
(`agent/loop.py`); die Dateien aus Regel 8e gibt es noch nicht.

- [ ] `data/ich/` mit SOUL, IDENTITY, RULES, USER, TRAITS, BOOTSTRAP als
      `*.example`-Vorlagen. `SYSTEM_TEMPLATE` schrumpft auf den
      Sicherheitskern.
- [ ] `migrate_from()`: `GRUNDLAGEN.md` → `RULES.md`.
- [ ] Budgets je Datei, Überlänge = nicht laden und melden. Budgets am Pi
      messen.
- [ ] Rechte nach 8f, Git-Commit je Änderung, Scanner vor dem Schreiben.
- [ ] Freigabe für SOUL/IDENTITY per Telegram-Knopf und Web.
- [ ] Merk-Hinweis alle 10 Turns, Sichern vor dem Verdichten, Traum im
      Leerlauf, TRAITS höchstens 1 je 7 Tage, Wochenbilanz.
- [ ] Eigene Skills (Text frei, Code mit Freigabe), Curator archiviert.
- [ ] Index `rusqlite` bundled FTS5 in `chimera-sitzung`, `--index-neu`,
      RSS am Pi messen.

## Phase 5a — Umgebungshören im Ruhezustand — **verschoben, keine Prio**

**Zurückgestellt (smilez, 15.11.2026):** *„ein ‚vielleicht später' opt-in
Modul, das uns auf dem Pi aktuell zuviel Ressourcen frisst wegen dem kleinen
Audiotransformer-LLM — verschoben und keine Prio."* Nichts hier wird
begonnen, bevor die Phasen „Echte Lücken" und „Web-Aufträge" stehen.
Wenn überhaupt: eigenes Modul, **aus in der Vorgabe**.

Der folgende Entwurf ist das Zielbild, nicht der nächste Schritt. Details in
`docs/DESIGN.md`, Abschnitt „Umgebungshören im Ruhezustand".

- [ ] Tagger-Schicht, die Zipformer und CED gleich aussehen lässt —
      sherpa-onnx spricht beide unterschiedlich an. Das Modell ist eine
      Einstellung, kein Architekturmerkmal
- [ ] Voreinstellung CED-tiny (5,9 MB, 0,83 s gegen 4,71 s auf dem
      Pi Zero 2 W, laut Noisys Messung)
- [ ] Schwellenfaktor je Modell: CED liefert flachere Wahrscheinlichkeiten
- [ ] Ebene 1: kleine Reflextabelle für Sofortreaktionen (Knall, Lachen),
      ohne Modell, unter 1 s
- [ ] Ebene 2: Stimmungslage aus den letzten Minuten, lokal über Mischen
      und Variieren
- [ ] Ebene 3: Lagebeschreibung an das Sprachmodell, Antwort ist ein
      Mood-Name, eine Mischanweisung oder ein neuer Mood
- [ ] **Nur im Ruhezustand** hören; Wake-Word oder Taste beendet es
      (Regel 3b)
- [ ] Anfragen begrenzen (Mindestabstand, Auslösung bei deutlicher
      Änderung) — das Modell wird pro Situation befragt, nicht pro Geräusch
- [ ] Netzausfall: Ebene 1 und 2 laufen weiter, Zustand wird angezeigt
- [ ] **Auf Hardware messen:** Bildrate des Renderers mit laufendem
      Tagging; falls zu teuer, Taktrate senken

## Phase 5 — Sprache

Einzeln nachrüstbar, in dieser Reihenfolge.

> **Achtung, die Modellwahl unten muss überprüft werden.** HATFaces hat auf
> einem Cortex-A55 (RK3566) 8 Varianten über 18,6 min vermessen und kommt
> zum umgekehrten Ergebnis dessen, was hier stand:
>
> **fp32 schlägt int8 um Faktor 1,7.** Grund: Der Kern hat kein I8MM, das
> int8-Matrixprodukt fällt auf skalare Pfade zurück, während fp32 NEON
> voll nutzt. Ausgeschlossen wurden dort außerdem alle fp16
> (Laufzeit-Unverträglichkeit) und alle `high`-Varianten (thermisch nicht
> tragbar).
>
> **Was sich überträgt und was nicht:** Der Pi Zero 2 W hat Cortex-**A53**,
> ebenfalls ohne I8MM — das *Argument* gilt also. Die *Zahlen* nicht: Der
> A53 ist schwächer, RTF 0,63 wird er nicht erreichen. Es genügt aber, die
> zwei plausiblen Varianten zu prüfen statt acht.
>
> Auswahlregel: **fp32 vor int8, `low` vor `medium`, fp16 gar nicht.**
> Quelle: `../VERGLEICH-HATFACES.md`, HATFaces
> `docs/konzept/03_Stand_2026-04-17.md`.

- [ ] **Sprachkanal anschließen:** Die Betriebsart `mode="voice"` (kürzere
      Ausgabe) existiert im Telegram-Kanal, hat aber noch keine Ein- und
      Ausgabe — sie hängt an dieser Phase.
- [ ] sherpa-onnx auf der Zielhardware, Modelle laden
- [ ] VAD (`silero_vad_v5`)
- [ ] **Aufnahme mit Energie-VAD als Rückfall** (ohne Modell, ~0 CPU):
      sox-`silence` mit Start-/Endschwelle, 1,5 s Stille beendet den Satz,
      harte Höchstdauer; Schwelle aus dem **nachgeführten Geräuschpegel**
      (0,35 s alle 30 s, RMS×100, +1, geklemmt 2–60, geglättet 0,7/0,3).
      Muster aus dem Whisplay-Chatbot (GPL-3.0, nachgebaut — HERKUNFT `docs/HERKUNFT.md`, Abschnitt „Sprachverarbeitung").
- [ ] **Satzstrom statt fertiger Antwort** (Voraussetzung für RTF > 1):
      LLM-Text beim Eintreffen an Satzzeichen trennen, kurze Sätze zu
      ≤ 60 Zeichen bündeln, jeden Satz sofort an die TTS, bis zu 5
      Synthesen parallel, Wiedergabe **in Reihenfolge**, leerer Ton einmal
      wiederholt, Watchdog „Dauer + 2 s". Text vorher für die TTS reinigen
      (URLs, Markdown, Emoji). Muster: HERKUNFT `docs/HERKUNFT.md`, Abschnitt „Sprachverarbeitung".
- [ ] **ALSA-Besitz**: vor der Aufnahme den Wiedergabeprozess beenden und
      ~500 ms warten, bis das Gerät frei ist; danach neu starten.
- [ ] STT: **fp32-Variante zuerst messen**, nicht die int8 (bisher war
      `nemo-fast-conformer-ctc-en-de-es-fr-int8` vorgesehen), Latenz messen
- [ ] TTS: **`low`/fp32 zuerst**, dann `medium`/fp32 zum Vergleich
      (bisher war `thorsten_emotional-medium-int8` vorgesehen)
- [ ] **RTF auf dem Gerät messen, nicht übernehmen.** Grenze: RTF < 1,2 für
      Dialog, sonst blockiert die Ausgabe
- [ ] TTS-Emotion an Mood koppeln (Architekturregel 4b)

### Mienenspiel beim Sprechen (`docs/DESIGN.md`, Abschnitt „Mienenspiel beim Sprechen")

- [ ] Mundphase folgt der Lautstärke der Sprachausgabe (Regel 4c), sobald es
      sie gibt.
- [ ] Mundform folgt der Lautstärke der Sprachausgabe, jedes Bild
- [ ] Kopfbewegung und Pausen aus dem Sprachsignal, ~100 ms
- [ ] Sprachmodell liefert **Regieanweisung zum Satz** (Mood-Name oder
      Mischung), keine Einzelbilder — Latenz macht alles andere unmöglich
- [ ] **Messen:** hält der Renderer 15 Bilder/s, während gesprochen wird?
- [ ] Falls nicht: Bildrate beim Sprechen senken, aufwendige Ebenen
      aussetzen, Sprachausgabe stückweise erzeugen
- [ ] Wake-Word prüfen — die KWS-Modelle sind nicht auf deutschem Material
      trainiert. Wenn "Hey Chimera" unzuverlässig ist: eigenes Keyword
      trainieren oder Button als Auslöser
- [ ] Speicherverbrauch gegen Architekturregel 5 nachmessen
- [ ] Falls nötig: Modellrotation (STT und TTS nie gleichzeitig geladen)

## Phase Freigaben — Werkzeuge auf Zeit freigeben (DESIGN: Regel „Freigabe je Werkzeug auf Zeit“)

Entschieden (smilez, 12.11.): geschaltet wird in **Web-Oberfläche und
Telegram**; die Freigabe hängt am **Werkzeug**, Ziele sind die Ausnahmen
(Positiv- und Negativliste); „für immer“ ist erlaubt.

- [ ] **Stufe 1 — Zustand, Türen, Ablauf: gebaut 12.11.** (CHANGELOG;
      `config/freigaben/freigaben.json`, Ops `freigabe_lesen`/`setzen`/
      `pruefen`, Web-Modul `freigaben`, Telegram `/frei`, Protokoll
      `state/log/freigabe.log`). **Der erste Gerätelauf ging in die Hose**
      und ist behoben: die Datei lag in `config/` und war damit nicht
      schreibbar (Regel 5t) — jetzt eine eigene Ablage, die der Installer
      anlegt und die Unit beschreiben darf; Wächter
      `tests/test_ablagen_wirksam.py`. **Am Gerät belegt** (Stand `75012bc`,
      13 Module ohne Fehler): setzen → Datei und Protokoll entstehen, Prüfung
      erlaubt `gut.example` und lehnt `bose.example` über die Negativliste ab,
      „aus“ führt zurück auf die Positivliste. **Die Anzeige hat seit 13.11.
      einen Autotest:** `tests/js/freigaben_anzeige.mjs` (in Node, mit
      minimalem DOM-Ersatz, lädt die echte `freigaben.js`) prüft die Rechnung
      *und* dass die Karte den Text wirklich zeigt — 21 Punkte, Rahmen
      `tests/test_freigaben_anzeige.py`, Gegenprobe
      `tests/gegenprobe_freigaben_anzeige.py` (5 Verfälschungen, alle rot).
      **Der Befund von damals** („eine abgelaufene Freigabe zeigt wieder
      ‚fragt einzeln‘ und sagt nicht, dass sie abgelaufen ist“) **fällt mit
      dem Ablauf weg** — es gibt keinen mehr.
- [ ] **Stufe 2 — Prüfpunkt im Gateway: für `web_abruf` gebaut 12.11.**
      (CHANGELOG): `abruf::durchgang` fragt `freigaben::pruefen`, bevor es
      verbindet; Ablehnung nennt Werkzeug, Ziel und Grund. Offen: **jeder
      weitere** ausgehende Weg braucht denselben Prüfpunkt — heute hat ihn
      nur `web_abruf`.
- [ ] **Befund 12.11. — Ursache gefunden und behoben (13.11., `Werkzeug-Formen`):**
      `op: chat` am Gerät blieb ohne Werkzeugaufruf. Ursache war **nicht** das
      Streaming und nicht das Modell: das Gateway nahm nur die eigene
      Werkzeug-Form (`{name, description, parameters}`) und **verwarf jede
      andere still** — ein Aufrufer mit der OpenAI-Form
      (`{type:function, function:{…}}`) schickte also ohne Werkzeuge, das
      Modell antwortete mit Text. Gemessen am laufenden Gateway: mit der
      eigenen Form und `stream: true` (Gateway-Vorgabe) kommt der Aufruf
      sauber zurück (`list_dir`, `{"pfad": "/tmp"}`); direkt am Modellserver
      liefert der Strom genau **einen** Block mit `tool_calls` und 127
      Zeichen `thinking`. Jetzt werden **beide** Formen angenommen, und ein
      Werkzeug-Satz, der komplett durchfällt, ist ein Fehler
      (`werkzeuge_ungueltig`) statt eines stillen Verzichts. Tests
      `ollama::tests::werkzeuge_kommen_in_beiden_formen_an` und
      `…::werkzeuge_ohne_namen_sind_ein_fehler_kein_stiller_verzicht`
      (Gegenproben von Hand, beide rot).
      **Offen bleibt:** die Meldung „Ollama lieferte eine leere Antwort" ist
      **nicht reproduziert**. **Gebaut 13.11.:** `message.thinking` wird jetzt
      gelesen — ein Modell, das nur denkt, meldet `nur_gedacht` mit Länge und
      Auszug statt „leer" (CHANGELOG, Gegenprobe `rust/gegenprobe-denken.sh`).
      Ob „leer" je vorkam, bleibt offen; die Meldung sagt jetzt aber, woran es
      liegt. **Die Zeitgrenze ist ebenfalls benannt** (13.11.): Ein Abbruch nach
      300 s heißt jetzt `zeitgrenze` statt „nicht erreichbar". Gemessen: ein
      warmer Chat mit `qwen3.6:27b` braucht 31 s — die Grenze greift im
      Normalfall also nicht. Ob ein sehr langer Gedankengang sie reißt, ist
      nicht gemessen; dafür bräuchte es einen Versuch mit einer bewusst
      schweren Aufgabe.
- [ ] **Stufe 3 — Prüfpunkt im Ausführer: für `run_command` gebaut und am
      Gerät belegt** (12.11., `02fb472`; entschieden: „Gateway fragen",
      CHANGELOG). **`ssh` hat diesen Weg jetzt bekommen** (12.11., `bbb8e1d`):
      das Gateway fragt die Freigabe, öffnet die Verbindung und reicht den
      Deskriptor weiter — der Ausführer bleibt ohne Netz (Phase
      Fernausführung). Im normalen Weg (`run_command`) bleibt `ssh`
      gesperrt.
## Phase Fernausführung — `ssh` durch das Gateway (DESIGN: Regel „Jedes Werkzeug bekommt nur seine Rechte")

Entschieden (smilez, 12.11.): Alles, was Chimera ins Netz will, geht durch
das Gateway — auch `ssh`. Der Ausführer bleibt ohne Netz. **Gebaut 12.11.
abends** (CHANGELOG: Host-Tabelle, `op: ssh`, Deskriptor-Übergabe, feste
`argv`, Agenten-Werkzeuge `ssh` und `ssh_vorschlag`). Offen bleibt:

- [ ] **Tailscale auf dem Gerät einrichten** (Entscheidung 13.11. smilez:
      **soll auf den Pi, opt-in** — keine Voraussetzung). Gebaut ist die
      **Anzeige**: `tailscale.rs` liest die LocalAPI (nur `GET`) und legt eine
      Zeile „Netz/Tailnet" auf die Statusseite; ohne `tailscaled` steht dort
      „nicht eingerichtet". **Offen ist die Einrichtung selbst** und die
      braucht den Nutzer:
      (1) Paket installieren (`apt install tailscale`), Dienst starten;
      (2) Anmeldung am Headscale mit einem **Preauth-Key**:
          `tailscale up --login-server https://<headscale> --authkey <key>` —
          ein Geheimnis, das nicht durch einen Agentenlauf gehen soll;
      (3) danach zeigt die Statusseite Zustand und Peers ohne weiteres Zutun.
      Sobald `tailscaled` läuft, ist außerdem zu prüfen: erreicht `web_abruf`
      ein Ziel im Tailnet **nur** mit Positiv-Eintrag (100.64.0.0/10 gilt seit
      `3d9ed82` als eigene Adresse).

## Phase 6 — Agent-Härtung

Die fünf Muster aus `docs/DESIGN.md`, Abschnitt „Übernommene Muster aus OpenMinis (nachgebaut, nicht kopiert)" sind gebaut und verdrahtet.
Offen bleibt:

- [ ] **Ausführer `chimera-sohelper` — Regeln und Socket gebaut** (11.11.;
      `rust/crates/sohelper`): Regeln aus `safety.py` portiert (10 Tests),
      Socket mit `ping`/`run`/`read`/`write`/`list`, Netzprogramme immer
      abgelehnt, Pfadschutz mit Symlink-Auflösung, Ausgabetexte wie in
      `tools.py`. **Offen:** Nutzer `chimera-sohelper` und Ordner
      `/opt/chimera/sohelper` (700), Unit mit Socket und
      Installer-Modul samt Rückbau; **Gleichheitstest gegen die
      Python-Seite** (die Fälle aus `tests/test_agent.py` über den Socket).
      Der Ausführer darf das venv benutzen (Interpreter, Pakete), die Unit
      sperrt aber `InaccessiblePaths=/opt/chimera/config` — die Schlüssel
      sieht er nicht (entschieden 11.11.). **Nutzer, Ordner und Unit sind
      gebaut** (11.11.: `lib/sohelper.sh`, Schritt `99-sohelper`, Rückbau);
      am Gerät noch nicht eingespielt.
- [ ] **Verhalten am Gerät im Betrieb beobachten:** die Werkzeuge sind
      am 11.11. über den Socket durchgeschaltet (CHANGELOG); offen ist,
      wie sich lange Befehle und Zeitüberschreitungen im Alltag zeigen.
- [ ] Auslagern bei `Action.OFFLOAD`: erkannt wird es, getan noch nicht
- [ ] Schleifenzustand auf die RGB-LED (braucht Hardware)
- [ ] **Regel 10q, Messen:** `VmRSS`/`VmHWM`/`VmSwap` je Arbeitsschritt ins
      Protokoll, mit Gegenprobe über `numpy.ones(...)`
- [ ] **Regel 10q, Begrenzen:** Selbstbegrenzung mit eigenem Exitcode,
      Schwelle als Anteil von `MemTotal` in der Profiltabelle
- [ ] **Regel 10q, Nachweis:** beim Start im Kernelprotokoll nach einem
      Speichertod des Vorlaufs suchen
- [ ] **Regel 10p:** Startmarke und Quarantäne, spätestens mit dem ersten
      gespeicherten Zustand, den der Start liest (Gesichter 8b,
      `active_model.json`)
- [ ] **Zu entscheiden:** Speicher-Controller am Pi einschalten
      (`cgroup_enable=memory`, Bootdatei) oder bei der Selbstbegrenzung
      bleiben. Der RPi-Kernel startet mit `cgroup_disable=memory`, und
      `MemoryMax=` wirkt dort nicht (gemessen)
- [ ] Prüfung des Speicher-Controllers, falls `MemoryMax=` je in die Unit
      kommt (10q) — die Unit trägt es bewusst nicht

## Phase 7 — Restliche Peripherie

- [ ] Das Display zeigt einen Zustand erst nach dem Neustart des Dienstes
      richtig: Am Pi nach der Änderung von `SPEAK` ansehen und mit dem
      Dienstprotokoll abgleichen (Ausdruck, Statuszeile, LED).
- [ ] **Bedeutung der Gesten** (DESIGN `docs/DESIGN.md`, Abschnitt „Umgebungshören im Ruhezustand"): kurz = Umgebungshören
      beenden/Gespräch öffnen, lang = Gespräch beginnen, halten =
      Push-to-Talk, doppelt = abbrechen, dreifach = zurück. Hängt am
      Audio-Prozess (Phase 5). Bis dahin: Protokoll und LED-Quittung.
- [ ] **Push-to-Talk über `halten`/`halten_ende`** — *zurückgestellt 3.11.,
      solange es kein Audio-Modul gibt.* Die Geste ist fertig und am Gerät
      belegt (Klammer `halten` → `halten_ende`), es fehlt der Verbraucher:
      Aufnahme starten (Mikrofon, VAD) und stoppen (Transkription). Sobald
      der Audio-Prozess steht, ist es ein Aufrufpaar — die Erkennung muss
      dafür nicht angefasst werden.
- [ ] **Joystick (5-Wege) der neueren HAT-Revision** als Option prüfen:
      BOARD 32/33/31/29/37, active-low mit internem Pull-up, 20 ms
      Entprellung (HERKUNFT `docs/HERKUNFT.md`, Abschnitt „Der Treiber: Stand unseres Nachbaus"). Erst am Gerät feststellen, ob unsere
      Revision die Schalter hat — dann Opt-in im Panel, kein Zwang.
- [ ] Software-PWM bei Zwischenwerten: Backlight 50 % kostet ~9 % eines
      Kerns (1 kHz-Takt in Python). Kandidat: Backlight nur an/aus oder
      Takt senken, nach Sichtprüfung auf Flackern; zweiter Kandidat ein
      kleiner Rust-Helfer (HERKUNFT `docs/HERKUNFT.md`, Abschnitt „Was das für Rust heißt").
- [ ] Lautsprecher-Routing, Lautstärkeverwaltung — dabei **zwei** Dinge:
      `asound.conf` mit `dmix`/`dsnoop` (48 kHz, S16, period 1024,
      buffer 4096), damit Aufnahme und Ausgabe gleichzeitig gehen; und
      eine **wahrgenommene Lautstärkekurve** 0–100 % → Codec-Wert. Die
      Tabelle des Herstellers ist GPL-2.0 und wird nicht übernommen
      (HERKUNFT `docs/HERKUNFT.md`, Abschnitt „Ton: was uns fehlt und was wir nicht anfassen") — eigene Messung oder Formel.
- [ ] PiSugar-Akkustand als Mood-Eingang
- [ ] **UPS HAT (C)** (Waveshare, INA219 an I2C 0x43) als zweite
      Akkuquelle: `src/chimera/power/`, Erkennung im Boot-Abgleich,
      Installer-Modul 45. Vorlage: Gotchi-Fork `src/hardware/battery.py`.
- [ ] HAT-EEPROM der Whisplay (nur ES8389-Fassung) als Opt-in-Quelle
- [ ] Testton nach dem Laufzeit-Laden des Tons (automatische Abnahme:
      Lautsprecher → Mikro R, Spitze bei 1 kHz)
- [ ] Thermal-Hack neu kalibrieren (Agent-Grundlast einrechnen)

## Phase 8 — Installer

Entwurf steht in `docs/INSTALLER.md`. Der Installer traegt die
Plattformfrage, deshalb eigene Phase und nicht am Ende angehaengt.

### 8a — Geruest
- [ ] **Einstieg `chimera-installer.sh` — gebaut** (Repo-Wurzel; smilez,
      10.11.; DESIGN, Regel „Installerhelfer“): reicht an
      `installer/chimera-install` weiter, gleiche Optionen, gleicher
      Exitcode. **Offen:** ein Einstieg für den Deinstallierer
      (`uninstaller/chimera-uninstall` trägt keine Endung und ist in Git
      nicht ausführbar markiert); ob die innere Datei ebenfalls eine Endung
      bekommt (22 Dateien nennen sie, der Boot-Abgleich bestehender
      Installationen ruft sie auf); der Installationsbefehl in der README.
- [ ] **Abgleich mit den Vorlagen** (rag4ll `setup.sh` und
      `install-rag.sh`, llmcf `install.sh`; gelesen 10.11.). Chimera hat
      davon: Kopie in ein festes Verzeichnis mit Neustart von dort,
      Schritte mit Exitcodes, Manifest, Protokoll je Lauf, `--dry-run`.
      Es fehlen: die Frage nach der Ollama-Adresse beim ersten Lauf (Modul
      95 ist geplant; beide Vorlagen fragen mit Vorgabe, wenn kein
      Terminal da ist) und ein Schlussbild, das sagt, wo was liegt und wie
      man startet (der Lauf endet heute mit „Fertig: N Modul(e)“).
- [ ] `--dry-run` und `--check` in den Modulen tatsaechlich auswerten
      (werden bisher nur durchgereicht)
- [ ] `VERSION` ins System stempeln, `chimera --version`

### 8b — Modul 10 `preflight` + Boardprofile  ✅ erster Wurf steht
Liefert sofort Nutzen: klaert die offenen Fragen zum Zielgeraet.
**Von Anfang an mit beiden Boards im Blick** (`docs/INSTALLER.md`, Abschnitt „Boarderkennung") —
sonst bedeutet Portieren spaeter ein Durchsuchen aller Module.
- [ ] **Offen, braucht Hardware:** laesst sich daraus V1 gegen V2
      unterscheiden? Bis dahin bleibt die Warnung stehen
- [ ] Warnen, wenn ungeteilte Kernelupdates aktiv sind
- [ ] Protokolldatei statt nur Ausgabe auf dem Schirm

### 8c — Module 20–70 fuer Pi Zero 2 W
Der einfache Fall: Header kommen aus dem Distributionspaket.
- [ ] Systempakete, Header (Stufe 1), Whisplay-Treiber bauen
      — Module 20/30/40 stehen im Code; was auf echter Hardware gelaufen
      ist, steht in `docs/HARDWARE-BEFUNDE.md`
- [ ] Overlay, kollidierende **umbenennen** statt loeschen
- [ ] Bootmethode erkennen statt `u-boot-update` vorauszusehen
- [ ] ALSA-Konfiguration

### 8d — Module 80–99
- [ ] Headless prüfen: kein Desktop-Paket wird nachgezogen
- [ ] **zram einrichten, 75 % des Arbeitsspeichers** (Regel 5e)
- [ ] **Auslagerungsdatei, ein Viertel des Systemdatenträgers** — auf dem
      Pi die SD, auf dem Radxa der eMMC (laeuft damit ohne SD)
- [ ] `vm.swappiness` niedrig halten; Auslagerungsmenge protokollieren
- [ ] Auf beiden Boards gleich einrichten — auch wo es nicht nötig wäre
- [ ] Python-Umgebung, Modelle laden und Pruefsummen verifizieren
- [ ] `.env` aus Vorlage, Ollama-Adresse erfragen
- [ ] `migrate_from()` fuer Uebergaenge (I2)
- [ ] Deinstallation, die den Ausgangszustand wiederherstellt

### 8e — Radxa Zero 3W: Portierung
**Zuletzt, gegen ein bereits laufendes Chimera auf dem Pi.** Sonst
debuggt man den Modulbau gegen eine Baustelle und weiss bei jedem Fehler
nicht, ob es der Treiber oder der eigene Code war.
Wenn 8b richtig gebaut ist, ist die Portierung im Wesentlichen **ein
ausgefuellter Profileintrag plus Header-Stufe 2/3**.
Analyse in `docs/INSTALLER.md`, Abschnitte „Boarderkennung" und „Modul 30 — Kernel-Headers".

- [ ] Radxa-Profileintrag ausfuellen (SPI3 CS0, Overlay-Ziel `/boot/dtbo`,
      kollidierende Overlays, Bootmethode je Distribution)
- [ ] Radxa-Debian **und** DietPi als getrennte OS-Faelle behandeln
- [ ] Tabelle bekannter Kombinationen (Board, Kernelversion, Quelle,
      Pruefsumme) statt einer fest verdrahteten Version
- [ ] Headers-Paket laden, Pruefsumme verifizieren
- [ ] **`dpkg-deb -x` in ein privates Verzeichnis** — niemals nach `/`
      entpacken (I5: merged-`/usr` wuerde zerstoert, dynamisch gelinkte
      Programme brechen)
- [ ] Versionskennung in `kernel.release` und `utsrelease.h` anpassen
- [ ] ARM64-Generatoreingaben ergaenzen, `cpucaps.h` und `sysreg-defs.h`
      erzeugen
- [ ] `fixdep` und `modpost` selbst bauen
- [ ] `/boot/config-<kver>` als `.config`, dann `olddefconfig` und
      `syncconfig` — sonst baut das Modul und laedt trotzdem nicht
- [ ] `modules_prepare` **nicht** aufrufen (laeuft bei Vendor-Kerneln endlos)
- [ ] `build`-Symlink setzen
- [ ] WM8960 aus Quelle bauen, falls im DietPi-Kernel nicht vorhanden
- [ ] Unbekannte Kernelversion ⇒ Abbruch mit Auskunft, kein Rateversuch

## Phase 8f — Selbstaktualisierung

Entwurf in `docs/SELBSTUPDATE.md`, Vorlage ist die PiHole-Routine.

- [ ] Sicherung mit Prüfung (Existenz, Kopie gelungen, nicht leer)
- [ ] Selbstprüfung: Dienst, Anzeige, Anbieter
- [ ] Gestufter Rollback mit Prüfung nach jeder Stufe
- [ ] Rückspielwerkzeug außerhalb des Updates, ohne Abhängigkeiten
- [ ] Mood-Bibliothek in die Sicherung
- [ ] Trockenlauf durchgehend; auf eMMC nachfragen
- [ ] Gegenprobe: Update absichtlich kaputt machen, Rollback muss greifen

## Phase 9 — Erstes Release

- [ ] CI: Tests der hardwarefreien Teile
- [ ] Secret-Scan vor jedem Push
- [ ] **Erst nach Hardware-Test:** `v0.1.0` taggen

---

## Offen / zu entscheiden

- **Web-Oberfläche** — jetzt Phase 4d (Modul-Plattform, 5m).
  Schlank, lokaler Port, kein Framework. Chimera muss ohne sie vollständig
  einsatzfähig bleiben (`docs/DESIGN.md`, „Headless"). Gehört in eine eigene Phase
  nach dem ersten Release.
- **Mood-Aufräumen:** Wenn der Agent dauerhaft speichern darf, wächst die
  Bibliothek unbegrenzt. LRU über `last_used`? Obergrenze?
- **Bleibt Telegram** die Hauptschnittstelle, wenn Mikrofon, Lautsprecher
  und Button da sind?
- **Wake-Word oder Button** als Gesprächsauslöser (siehe Phase 5).

---

## Phase 7 — Installer-Reste und Entwicklungswerkzeuge

- [ ] **Fremde zram-Verwaltung übernehmen.** Schritt 25 bricht heute mit
  benannter Meldung ab, wenn `systemd-zram-generator`, `rpi-swap` oder
  `dphys-swapfile` `/dev/zram0` verwaltet. Ziel: sichern und umstellen
  wie bei DietPi (Regel 5e).
- [ ] **Auslagerungsdatei ohne DietPi.** Schritt 25 meldet heute einen
  Befund, wenn `dietpi-set_swapfile` fehlt (Radxa mit anderem System).
- [ ] **`vm.swappiness` festlegen** — nach Messung (Regel 10g).
- [ ] **MCP-Server für Chimera.** Ein MCP-Server neuester Generation, der
  zuerst der Entwicklung den Zugriff auf die Testbench erleichtert und
  später dem Agenten den tooluse auf der eigenen Hardware. Zuerst ein
  Entwurf im DESIGN, dann Bau.
