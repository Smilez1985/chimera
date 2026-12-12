# Chimera — CLI-Referenz / CLI reference

Alle Befehle auf einen Blick, nach Kategorie. Die Tabellen sind gegen die
echten Programme geprüft (`tests/test_cli_doku.py`): Eine Option, die hier
fehlt oder nicht mehr existiert, lässt den Test rot werden.

All commands at a glance, by category. The tables are checked against the
real programs (`tests/test_cli_doku.py`): an option missing here, or one that
no longer exists, turns that test red.

**Stand / Status:** Optionen mit **(geplant / planned)** gibt es noch nicht;
sie stehen hier, damit die Planung sichtbar ist. Der Test prüft nur Optionen
ohne diese Marke. / Options marked **(geplant / planned)** do not exist yet.
The test ignores them.

| Kategorie / Category | Befehle / Commands |
|---|---|
| [1. Agent](#1-agent--agent) | `chimera` |
| [2. Installation](#2-installation--installation) | `chimera-install`, `chimera-uninstall` |
| [3. Gateway](#3-gateway--gateway) | `chimera-gateway` |
| [4. Anzeige & Hardware](#4-anzeige--hardware--display--hardware) | `python3 -m chimera.displays` |
| [5. Betrieb](#5-betrieb--operations) | `log-abgleich.sh` |
| [6. Entwicklung](#6-entwicklung--development) | `tools/*.py`, `tools/binary-ablegen.sh`, `installer/run-tests.sh` |
| [7. Umgebungsvariablen](#7-umgebungsvariablen--environment-variables) | `CHIMERA_*` |

Exitcodes: `0` in Ordnung / ok, `1` Befund / finding, `2` Aufruf oder
Konfiguration falsch / bad call or configuration, `3` Neustart nötig
(Installer) / reboot needed (installer).

---

## 1. Agent / Agent

### `chimera`

Der Agent. Ohne Option ein Terminal-Gespräch. / The agent. Without options an
interactive terminal conversation.

| Option | Wirkung / Effect |
|---|---|
| `-f`, `--frage TEXT` | Eine Frage stellen und aufhören. / Ask one question and exit. |
| `--telegram` | Die Telegram-Tür öffnen. / Open the Telegram door. |
| `--pruefen` | Nur zeigen, was vorhanden ist. / Only show what is available. |
| `--offline` | Nicht im Netz nach Anbietern suchen. / Do not search the network for providers. |
| `--dienst` | Als Dienst laufen: ohne Terminal, bis SIGTERM. / Run as a service: no terminal, until SIGTERM. |
| `--anbieter ID` | Anbieter wählen; setzt die Chat-Wahl für **alle** Türen (`wahl.json`). / Choose the provider; sets the chat choice for **all** doors (`wahl.json`). |
| `--modell NAME` | Modell wählen; setzt die Chat-Wahl. / Choose the model; sets the chat choice. |
| `--denken STUFE` | Denkstufe wählen: `aus`, `an`, `minimal`, `niedrig`, `mittel`, `hoch`, `max` — geprüft im Gateway, je Modell sind nicht alle belegt. / Reasoning level, validated by the gateway. |
| `-v`, `--ausfuehrlich` | Ausführliche Protokollierung. / Verbose logging. |
| `-h`, `--help` | Hilfe. / Help. |

Die drei Wahl-Optionen schreiben in dieselbe `wahl.json` wie Web und Telegram:
eine Wahl gilt der Sitzung, nicht einem Lauf. Ein leerer Wert (`--modell ""`)
**löscht** das Feld; ohne Angabe bleibt es, wie es ist. Geprüft wird im
Gateway — ein abgelehnter Wert endet mit Code 2, statt still ohne Wahl
weiterzulaufen. / The three choice options write to the same `wahl.json` as
the web UI and Telegram: a choice belongs to the session, not to one run. An
empty value (`--modell ""`) **deletes** the field; without the option it stays
as it is. The gateway validates — a rejected value exits with code 2 instead of
silently running without a choice.

Beispiele / Examples:

    chimera -f "Wie spät ist es?"
    chimera --pruefen
    chimera --anbieter deepseek --modell deepseek-flash --denken hoch

---

## 2. Installation / Installation

### `chimera-install`

Der Installer, ein Modul nach dem anderen, idempotent. / The installer, one
module after another, idempotent.

| Option | Wirkung / Effect |
|---|---|
| `--only PRÄFIX` | Nur das passende Modul (z. B. `10`). / Only the matching module. |
| `--hardware` | Nur Hardware-Module (40 45 50), der Boot-Abgleich. / Only hardware modules (boot reconcile). |
| `--list` | Module auflisten. / List modules. |
| `--dry-run` | Nichts ändern, nur berichten. / Change nothing, only report. |
| `--check` | Nur prüfen, der Exitcode sagt den Zustand. / Check only; the exit code tells the state. |
| `--log-dir DIR` | Ablage des Protokolls. / Where the log goes. |
| `--downgrade=true` | Älteren Stand bewusst nach `source/` übernehmen. / Deliberately accept an older source. |
| `--mit GRUPPE` | Opt-in-Recht für den Dienstnutzer (`i2c`, `video`). / Opt-in group for the service user. |
| `-h`, `--help` | Hilfe. / Help. |

Umgebung bei einem Lauf (Auswahl, alle in Abschnitt 7) / Environment for a run
(selection, all in section 7): `CHIMERA_WEB_PASSWORT`, `CHIMERA_RUST_LOKAL`,
`CHIMERA_ANZEIGE`.

Beispiele / Examples:

    sudo sh chimera-installer.sh --dry-run
    sudo env CHIMERA_WEB_PASSWORT='…' sh chimera-installer.sh
    sudo sh chimera-installer.sh --only 99

Einstieg ist `chimera-installer.sh` in der Repo-Wurzel (Klon oder
entpacktes Zip). Die Datei reicht an `installer/chimera-install` weiter:
dieselben Optionen, derselbe Exitcode. / The entry point is
`chimera-installer.sh` in the repository root (clone or unpacked zip). It
hands over to `installer/chimera-install`: same options, same exit code.

### `chimera-uninstall`

Der Rückbau. Die einzige Wahrheitsquelle ist das Manifest
(`/opt/chimera/state/manifest.tsv`); ohne Manifest wird nichts entfernt. Läuft
in umgekehrter Modulfolge, idempotent. / The uninstaller. The only source of
truth is the manifest; without it nothing is removed. Runs modules in reverse
order, idempotent.

| Option | Wirkung / Effect |
|---|---|
| `--only PRÄFIX` | Nur der passende Schritt. / Only the matching step. |
| `--list` | Schritte auflisten. / List steps. |
| `--dry-run` | Nichts ändern, nur berichten. / Change nothing, only report. |
| `--manifest DATEI` | Anderes Manifest verwenden. / Use another manifest. |
| `--remove-packages` | Auch die von Chimera installierten Pakete entfernen (Vorgabe: behalten). / Also remove packages Chimera installed (default: keep). |
| `--log-dir DIR` | Ablage des Protokolls. / Where the log goes. |
| `--daten-loeschen` | Gedächtnis und Moods im Home löschen (Opt-in). / Delete memory and moods (opt-in). |
| `--logs-loeschen` | Protokolle löschen (Opt-in). / Delete logs (opt-in). |
| `-h`, `--help` | Hilfe. / Help. |

**Geplant / Planned** — Ebenen, einzeln wählbar, Vorgabe überall „bleibt“.
Levels, selectable one by one, everything is kept by default:

| Option | Entfernt zusätzlich / Also removes |
|---|---|
| `--abhaengigkeiten-loeschen` **(geplant / planned)** | venv, neu installierte Pakete, Cache. / venv, newly installed packages, cache. |
| `--agent-loeschen` **(geplant / planned)** | Agent-Dateien: Gedächtnis, `ich/`, Sitzungen, Moods (Alias: `--daten-loeschen`). / Agent files: memory, `ich/`, sessions, moods. |
| `--einstellungen-loeschen` **(geplant / planned)** | `.env` (Schlüssel, Anbieter, Hash), `wahl.json`. / `.env` (keys, providers, hash), `wahl.json`. |
| `--alles` **(geplant / planned)** | Alle Ebenen. / All levels. |

Beispiele / Examples:

    sudo sh uninstaller/chimera-uninstall --dry-run
    sudo sh uninstaller/chimera-uninstall --daten-loeschen --logs-loeschen

---

## 3. Gateway / Gateway

### `chimera-gateway`

Das Gateway: der einzige Prozess mit Netzzugang (Regel 5n). / The gateway: the
only process with network access.

| Option | Wirkung / Effect |
|---|---|
| `--version` | Version ausgeben. / Print version. |
| `--pruefen` | Selbstprüfung als JSON (für den Installer). / Self-check as JSON. |
| `--dienst` | Dienstbetrieb: den von systemd übergebenen Socket bedienen. / Service mode: serve the socket handed over by systemd. |
| `--dienst --socket PFAD` | Ohne systemd selbst binden. / Bind yourself, without systemd. |
| `--passwort-hash` | Passwort von stdin lesen, Hash für `CHIMERA_WEB_PASSWORT_HASH` ausgeben (mind. 8 Zeichen). / Read a password from stdin, print the hash for `CHIMERA_WEB_PASSWORT_HASH` (min. 8 chars). |
| `--ping [PFAD]` | Gateway fragen (Vorgabe `/run/chimera/gateway.sock`), rc 0 = antwortet. / Ask the gateway, rc 0 = answers. |
| `--wahl [PFAD]` | Die Wahl des Gateways zeigen (JSON): Teilstücke (Strom), Modellkette, Suchquellen. / Show the gateway's choice as JSON: streaming, model chain, search sources. |
| `--wahl-stream an/aus [PFAD]` | Teilstücke umschalten; gilt für alle Türen (GUI, Chat, Telegram), weil es eine Eigenschaft des Gateways ist. Geschrieben wird im Dienst. / Toggle streaming; applies to all doors because it is a property of the gateway. |
| `--module-neu NAME --titel-de TEXT` | Web-Modul aus der Vorlage anlegen (Regel 5v). Prüft mit demselben Code wie das Laden, überschreibt nie. / Create a web module from the template; checks with the same code as loading, never overwrites. |
| `--titel-en TEXT` | (bei `--module-neu`) Titel englisch; Vorgabe = deutscher Titel. / English title; default = German title. |
| `--symbol ZEICHEN` | (bei `--module-neu`) Zeichen vor dem Titel im Menü. / Character before the menu title. |
| `--reihenfolge N` | (bei `--module-neu`) Position im Menü, Vorgabe 100. / Menu position, default 100. |
| `--recht NAME` | (bei `--module-neu`, mehrfach) Recht, das das Modul verlangt; nur Rechte aus der Liste des Gateways. / Right the module asks for (repeatable); only rights known to the gateway. |
| `--ziel VERZ` | (bei `--module-neu`) Zielverzeichnis, Vorgabe `.`. / Target directory, default `.`. |
| `--module-pruefen VERZ` | Web-Modul prüfen und die SHA-256-Prüfsumme nennen (JSON). / Check a web module and print its SHA-256 checksum. |
| `--module-vorlage` | Die Variablen der Vorlage ausgeben. / Print the template variables. |
| `--modul-dienst VERZ` | Eine Modul-Dienst-Unit prüfen und fertig melden (Regel 5v, Punkt 4b). / Check a module service unit and report when done. |
| `--modul-dienst-plan MODULVERZ ZIELVERZ` | Den Plan für die Modul-Dienste ausgeben, ohne etwas zu ändern. / Print the module service plan without changing anything. |
| `--mojo` | Dienste, Sockets, gescheiterte Units, Speicherkarte (SD) und Arbeitsspeicher (RAM) prüfen; jeder Befund nennt Ursache, Beleg und Weg. Ohne `--miracle` ändert es nichts. Exitcode 0 sauber, 1 Warnung, 2 Fehler. / Check services, sockets, failed units, SD card and RAM; every finding names cause, evidence and fix. Changes nothing without `--miracle`. |
| `--miracle` | (mit `--mojo`) Sanfte Reparaturen ausführen (Neustart, Socket nachziehen, fehlende Python-Pakete nachladen), danach nachprüfen; höchstens 2 wirkungslose Versuche je Gegenstand und Stunde. / (with `--mojo`) Run the gentle repairs, then re-check. |
| `--json` | (mit `--mojo`) Bericht als JSON ausgeben. / (with `--mojo`) Print the report as JSON. |
| `--datei PFAD` | (mit `--mojo`) Bericht zusätzlich als Datei ablegen (Vorgabe `state/mojo-letzter.json`). / (with `--mojo`) Also store the report as a file. |
| `-h`, `--help` | Hilfe. / Help. |

Das Passwort nie als Argument übergeben (Prozessliste). / Never pass the
password as an argument (process list).

    echo 'MeinPasswort' | chimera-gateway --passwort-hash

---

## 4. Anzeige & Hardware / Display & hardware

### `python3 -m chimera.displays`

| Befehl / Command | Wirkung / Effect |
|---|---|
| `erkennen [--json]` | Welche Anzeige steckt dran? rc 0 gewählt, 1 nicht. / Which display is attached? |
| `liste` | Bekannte Module mit Kurzdaten. / Known modules. |
| `profil TYP` | `display.json` eines Moduls (JSON); liest der Installer. / A module's `display.json`. |
| `ton TYP [--json]` | Ton des Moduls bereitstellen (root): Overlays, Mixer, ALSA-Karte nachweisen. / Provide the module's audio (root). |
| `kennung DC [RST]` | ST7789-Kennung roh lesen (Messwerkzeug). / Read the ST7789 ID raw. |
| `mikro [--json]` | Mikrofone messen (Testtöne über den Lautsprecher): `beide`, `links`, `rechts`, `keins`. / Measure microphones. |

---

## 5. Betrieb / Operations

### `installer/bin/log-abgleich.sh`

Dienstprotokolle aus dem Arbeitsspeicher auf den Datenträger bringen. Wird von
der Dienst-Unit und einem Timer aufgerufen, nicht von Hand. / Copy service logs
from RAM to disk. Called by the unit and a timer, not by hand.

| Option | Wirkung / Effect |
|---|---|
| *(keine / none)* | Sofort abgleichen. / Sync now. |
| `--ruhig` | Nur abgleichen, wenn seit 120 s nichts geschrieben wurde oder die Karte über eine Stunde alt ist. / Only sync when idle for 120 s or the card copy is over an hour old. |

Braucht `CHIMERA_LOG_RAM` und `CHIMERA_LOG_KARTE`. / Needs both variables.

---

## 6. Entwicklung / Development

| Befehl / Command | Wirkung / Effect |
|---|---|
| `sh installer/run-tests.sh` | Alle hardwarefreien Installertests samt Gegenproben (über 15 Minuten). / All hardware-free installer tests with counter-checks. |
| `sh installer/tests/test-<name>.sh` | Ein Installertest. / One installer test. |
| `sh installer/tests/counter-check-<name>.sh` | Gegenprobe zu einem Test. / Counter-check for a test. |
| `python3 tests/test_<name>.py [--gegenprobe]` | Ein Python-Test, optional mit Gegenprobe. / One Python test. |
| `node tests/js/<name>.mjs` | Ein JS-Test ohne Browser (Dom-Ersatz im Test). Rahmen: `python3 tests/test_freigaben_anzeige.py` (Anzeige) bzw. `python3 tests/test_anbieter_kennung.py` (Kennung aus der Bezeichnung); ohne `node` übersprungen. / One browser-free JS test, wrapped by a Python test; skipped without node. |
| `python3 tests/gegenprobe_<name>.py` | Gegenprobe zu einem Python-/JS-Test. / Counter-check for a Python or JS test. |
| `python3 tests/gegenprobe_anzeigefelder.py` | Gegenprobe der Anzeigefelder (Bänder überlappen nicht, das Unwichtigere weicht, Text wird gekürzt statt abgeschnitten, zu kleiner Bereich ist ein Fehler). / Display-field counter-check. |
| `python3 tests/gegenprobe_anbieter_klassen.py` | Gegenprobe der Anbieter-Klassen (DeepSeek abgerechnet, unbekannter Typ kostenpflichtig, Klassen aus dem Typ statt aus der Zeile, nur Typen mit Chat-Modul). / Provider access/cost counter-check. |
| `python3 tests/gegenprobe_gesicht_und_verlauf.py` | Gegenprobe von Ruhegesicht und Verlaufsbereinigung (Textaufruf fliegt aus dem Fenster, Text daneben bleibt, Ergebnis ohne Aufruf fällt weg, `wartet` überschreibt das Agentengesicht nicht, gelöschter Ausdruck fällt auf IDLE). / Counter-check of the resting face and of the cleaned history window. |
| `python3 tests/gegenprobe_systemmeldungen.py` | Gegenprobe der Systemmeldungen (Hinweis steht nicht im Nutzertext, Ablage führt Herkunft, `_quelle` bleibt aus dem Verlauf, Abspielen gibt `system` zurück, Anthropic bekommt kein `system` in `messages`, eine Systemmeldung ist kein Rundenbeginn). / Counter-check of the system messages (hint not in the user text, provenance stored, marker kept out of the history, replay returns `system`, no `system` in Anthropic `messages`, no false round boundary). |
| `python3 tests/gegenprobe_gesicht_prompt.py` | Gegenprobe der Gesichtsanweisung im Prompt (nur mit Gesicht, Systemprompt bleibt bei wechselndem Ausdruck gleich, Kurzform steht am Ende der Nachricht, klein geschrieben, Werkzeugnamen genannt). / Counter-check of the face instruction in the prompt. |
| `python3 tests/gegenprobe_mood_ablage.py` | Gegenprobe der eigenen Moods (eingebauter Name bleibt, Namensform, ohne Vorbild abgelehnt, gespeichert, nur eigene in der Datei, Löschen geschützt, Tiefe, Herkunft, `prune`, Vorlage unberührt). / Counter-check of agent-created moods. |
| `python3 tests/gegenprobe_verdichten.py` | Gegenprobe des Verdichtens mit Verweis (Zeilenbezug, offene Punkte und Entscheidungen wörtlich, Rundenschnitt, frühere Verweise, Grenze von `nachlesen`, kein Modellaufruf). / Compaction-with-reference counter-check (line reference, verbatim open points and decisions, round boundary, earlier references, `nachlesen` limits, no model call). |
| `python3 tests/gegenprobe_chat_wahl.py` | Gegenprobe der Chat-Wahl der Türen (Wahl wird gelesen, nur die drei Felder, Ablehnung wird gemeldet, leerer Wert löscht, CLI-Deutung von „nicht angegeben", CLI schickt die Wahl mit, CLI bricht bei Ablehnung ab). / Chat-choice-across-doors counter-check (read, three fields only, rejection reported, empty deletes, CLI default handling, CLI sends the choice, CLI aborts on rejection). |
| `sh rust/gegenprobe-web.sh` | Gegenprobe der Web-Oberfläche. / Web UI counter-check. |
| `sh rust/gegenprobe-telegram.sh` | Gegenprobe der Telegram-Tür **und ihrer Einstellungen** (Token wird erst nach `getMe` abgelegt, 0600, kein Token in der Auskunft, Positivliste nur mit Token, kaputte Ablage ist ein Fehler). / Telegram door and settings counter-check. |
| `sh rust/gegenprobe-status.sh` | Gegenprobe der Status-Sonden. / Status probes counter-check. |
| `sh rust/gegenprobe-vorlage.sh` | Gegenprobe der Modul-Vorlage und Prüfsumme. / Module template and checksum counter-check. |
| `sh rust/gegenprobe-daten.sh` | Gegenprobe der Datenschicht (Anbieter, Schlüssel, Katalog, Wahl). / Data layer counter-check. |
| `sh rust/gegenprobe-anbieter.sh` | Gegenprobe der Anbieter-Schnittstelle und des Katalogs. / Provider API and catalogue counter-check. |
| `sh rust/gegenprobe-netzsuche.sh` | Gegenprobe der Netzsuche. / Network discovery counter-check. |
| `sh rust/gegenprobe-freigaben.sh` | Gegenprobe der Freigaben je Werkzeug (Negativliste, Ablauf, unbekanntes Werkzeug, Teilauftrag, Dauer, „aus“). / Per-tool grant counter-check. |
| `sh rust/gegenprobe-wahl.sh` | Gegenprobe der Wahl (Feld prüfen, Wert prüfen, Rest erhalten, Tür ohne Recht). / Choice counter-check (field, value, preserved rest, door without right). |
| `sh rust/gegenprobe-chatwahl.sh` | Gegenprobe der Chat-Wahl über alle Türen (leerer Wert löscht, Denkstufe geprüft und klein geschrieben, Nicht-Wählbares abgelehnt, falsche Stufe mit Gründen, Nummern, „keine Wahl" nicht erfunden, Web- und Telegram-Weg schicken sie mit). / Chat choice across doors counter-check. |
| `sh rust/gegenprobe-abruf.sh` | Gegenprobe des Webabrufs (Freigabe übergangen, eigene Adresse frei, Umleitung ungeprüft, Nicht-Text, keine Kürzung, falsches Schema, Anmeldung in der Adresse). / Web-fetch counter-check. |
| `sh rust/gegenprobe-ssh.sh` | Gegenprobe der Host-Tabelle (Vorschlag wirkt, Vorschlag überschreibt, Hostschlüssel fehlt, geändertes Ziel, Fingerabdruck geglaubt, Pfad als Schlüsselname, unbekannte Rechte, unbestätigter Host, freie Namen, known_hosts ohne Port). / Host-table counter-check. |
| `sh rust/gegenprobe-mojo.sh` | Gegenprobe von Mojo (Ursachen, Reparaturen, Nachprüfung, Meldung). / Mojo counter-check. |
| `sh rust/gegenprobe-quota.sh` | Gegenprobe des Guthabens (Währung je Pool, Herkunft, veraltet, Retry-After, Schlüssel vor dem Abruf, Grund statt Zahl, alter Stand, Frische, abgeschalteter Anbieter, Kennung). / Balance counter-check. |
| `python3 tests/gegenprobe_guthaben.py` | Gegenprobe der Guthaben-Texte (Komma, Währungen getrennt, veraltet, Grund statt 0, leerer Bestand). / Balance-text counter-check. |
| `python3 tests/gegenprobe_status_werkzeug.py` | Gegenprobe des Status-Werkzeugs (Op-Name `status_lesen`, keine Argumente mitgeschickt, Warnstufe wird benannt, „nicht lesbar" bleibt „nicht lesbar", leere Liste ist ein Verdacht). / Status-tool counter-check (op name, no extra arguments, level shown, unreadable stays unreadable, empty list is suspicious). |
| `python3 tests/gegenprobe_gesicht_haltezeit.py` | Gegenprobe der Standzeit eines gesetzten Gesichts (Dauer vom Aufruf, Dauer vom Ausdruck, bis zur Ablösung ohne Angabe, Zustand übernimmt nach Ablauf, Reflex bricht die Frist, `wartet` ausgenommen, Ablauf kehrt zum vorherigen Ausdruck zurück). / Counter-check of the hold time for an agent-set face (stays, state takes over after the delay, reflex breaks it, new command restarts it, `wartet` exempt, duration not zero). |
| `python3 tests/gegenprobe_nachhol_panel.py` | Gegenprobe der nachgeholten Anzeige (belegte Leitung wird nachgeholt, ein Defekt nicht, `bereit` erst nach dem Öffnen, Abstand des Plans, Planende setzt fort, letztes Bild wird nachgeholt, Licht und LED ziehen nach, `NullPanel` ist nie bereit, Hinweis wird geräumt). / Counter-check of the deferred display (busy line is retried, a defect is not, `bereit` only after opening, schedule spacing, plan end continues, last frame replayed, light and LED follow, `NullPanel` is never ready, notice cleared). |
| `python3 tests/gegenprobe_ambiente.py` | Gegenprobe der selbsttätigen Aktionen (Ruhe vor Aktion, Mindestabstand, Sperre je Ausdruck, gedeckelter Zufall, Tagesfenster, und dass der Dienst den Takt wirklich ruft). / Counter-check of spontaneous actions (idle only, minimum gap, per-expression cooldown, capped randomness, time windows, and that the service calls the tick). |
| `python3 tests/gegenprobe_schleife.py` | Gegenprobe der Agentenschleife (nacktes JSON wird als Aufruf erkannt, ein fremder Name nicht, die Rüge sagt „ausgeführt", die Wrap-up-Runde hat keine Werkzeuge und liefert das Ergebnis, Deckel 30). / Counter-check of the agent loop (bare JSON recognized, foreign name not, the reprimand tells the truth, the wrap-up round runs without tools and delivers the answer, turn cap 30). |
| `sh rust/gegenprobe-deepseek.sh` | Gegenprobe der DeepSeek-Anbindung (Bearer, 402 als »kein Guthaben«, Usage im Strom, `include_usage`, Denktext, Denken-aus, `tool_choice: required`, Usage-null als unbekannt, Argumente, eigene Reihenfolge). / DeepSeek adapter counter-check. |
| `sh rust/gegenprobe-denken.sh` | Gegenprobe der Antwort-Auswertung bei Denkmodellen (Denktext ignoriert, Auszug unbegrenzt, Denktext als Antwort, Aufruf neben Denktext als Fehler, Zeitgrenze als »nicht erreichbar«). / Reasoning-model answer counter-check. |
| `cd rust && cargo test --locked` | Rust-Tests. / Rust tests. |
| `python3 tools/check-globals.py` | Namen finden, die gelesen, aber nie definiert werden. / Find names read as globals but never defined. |
| `python3 tools/contact-sheet.py [ZIEL.png]` | Moods nebeneinander zeichnen. / Draw moods side by side. |
| `python3 tools/vorschau.py --mood ROCK [--out vorschau.png] [--bilder 6]` | Einen Ausdruck ohne Gerät als PNG zeichnen; `--datei mood.json` prüft einen eigenen Ausdruck und zeigt ihn, `--liste` nennt alle Namen. / Draw one expression to a PNG without a device. |
| `python3 tools/import-noisy-moods.py PFAD [ZIEL.json]` | Noisys 41 Moods als Startbestand übernehmen. / Import Noisy's 41 moods. |
| `tools/binary-ablegen.sh BINARY --art tor|sohelper [--commit KURZ] [--ohne-probe]` | Ein gebautes Binary nach `gateway/` bzw. `sohelper/` legen, mit Prüfsumme und Stand. Prüft Lauf und Version. / Place a built binary in `gateway/` or `sohelper/` with checksum and stand. |
| `tools/gateway-binary.sh BINARY [--commit KURZ] [--ohne-probe]` | Kurzform davon für das Gateway (`--art tor`). / Short form for the gateway (`--art tor`). |

Langläufer immer abgekoppelt starten (nicht im Turn warten). / Always start
long runs detached.

---

## 7. Umgebungsvariablen / Environment variables

**Zwei Dateien, zwei Leser.** Die `.env` (`/opt/chimera/config/.env`,
Vorlage `.env.example`, `root:chimera-gateway` 0640) liest **nur das Gateway**;
systemd reicht die Werte als root hinein, der Dienst sieht sie nicht. Der
Dienst liest `config/dienst.env` — dort stehen ausschließlich Namen, die
**kein Geheimnis** sind. Die Liste ist seit 11.11. **leer**: das Modell kommt
aus der Liste des Servers (DESIGN 5n), `OLLAMA_MODEL` liest niemand mehr.

Schlüssel nie in Ausgaben oder ins Repo. / **Two files, two readers.** The
`.env` is read by the **gateway only** (`root:chimera-gateway`, 0640); the
service reads `config/dienst.env`, which holds non-secrets only (the list is
empty since 11.11.: the model comes from the server's list, `OLLAMA_MODEL` is
gone). Never print keys or commit them.

### Beim Installieren / During install

| Variable | Wirkung / Effect |
|---|---|
| `CHIMERA_WEB_PASSWORT` | Web-Passwort im Klartext, nur für diesen Lauf; der Installer trägt den Hash ein. / Plain web password for this run only; the installer stores the hash. |
| `CHIMERA_RUST_LOKAL` | Pfad zu einem selbst gebauten `chimera-gateway` statt des ausgelieferten aus `gateway/`. / Path to a self-built `chimera-gateway` instead of the shipped one. |
| `CHIMERA_ANZEIGE` | Anzeigetyp festlegen, wenn die Erkennung nichts wählt. / Force a display type. |
| `CHIMERA_MIKRO_NEU` | `1`: Mikrofonmessung wiederholen. / Repeat the microphone measurement. |

### Im Betrieb (`.env`) / In operation (`.env`)

| Variable | Wirkung / Effect |
|---|---|
| `OLLAMA_API_BASE` | Adresse des Ollama-Servers — **nur das Gateway**. / Ollama server address, **gateway only**. |
| ~~`OLLAMA_MODEL`~~ | **Entfallen** (11.11.): Das Modell wird aus der Serverliste gewählt. Bleibt ein alter Eintrag stehen, hat er keine Wirkung. / Gone — the model is chosen from the server's list; a leftover entry has no effect. |
| `ANTHROPIC_API_KEY` | Anthropic-Schlüssel. / Anthropic key. |
| `ANTHROPIC_OAUTH_TOKEN` | Anthropic-Abo-Anmeldung. / Anthropic subscription login. |
| `OLLAMA_API_KEY` | Suchquelle `ollama` für `web_suche` (Free-Konto) — **nur das Gateway**. Fehlt der Schlüssel, wird die Quelle übersprungen und das gemeldet. / Search source `ollama` for `web_suche`; **gateway only**. Without a key the source is skipped and that is reported. |
| `CHIMERA_TELEGRAM_TOKEN` | Bot-Token vom BotFather; leer = Telegram aus. / Bot token; empty = off. |
| `CHIMERA_TELEGRAM_ALLOWED` | Erlaubte Nutzer-IDs, kommagetrennt (Pflicht mit Token). / Allowed user IDs (required with a token). |
| `CHIMERA_WEB_PASSWORT_HASH` | Passwort-Hash der Web-Oberfläche; leer = Oberfläche aus. / Web UI password hash; empty = UI off. |
| `CHIMERA_WEB_PORT` | Port der Oberfläche (Vorgabe 8080). / UI port (default 8080). |
| `CHIMERA_WEB_BIND` | Adresse der Oberfläche (Vorgabe `0.0.0.0`). / UI bind address (default `0.0.0.0`). |
| `CHIMERA_WEB_LAN_NUR` | `0` lässt Anfragen von außerhalb des eigenen Netzes zu (Vorgabe: nur Loopback, private und Link-Local-Adressen). / `0` allows requests from outside the local network (default: loopback, private and link-local only). |
| `CHIMERA_NETZSUCHE` | `0` schaltet die Netzsuche nach Ollama-Servern ab (Vorgabe: an). / `0` turns off the network search for Ollama servers (default: on). |
| `CHIMERA_NETZSUCHE_S` | Abstand der Netzsuche in Sekunden, mindestens 30 (Vorgabe 300). / Interval of the network search in seconds, at least 30 (default 300). |
| `CHIMERA_CONFIG_DIR` | Ort der Ablagen `anbieter`, `geheim`, `wahl` (Vorgabe `/opt/chimera/config`). / Location of the stores (default `/opt/chimera/config`). |
| `CHIMERA_STATE_DIR` | Ort des Katalogs (Vorgabe `/opt/chimera/state`). / Location of the catalogue (default `/opt/chimera/state`). |
| `CHIMERA_LOG_KARTE` | Ordner des Protokolls auf der Speicherkarte; Mojo prüft, ob dort geschrieben werden kann (setzt die Mojo-Unit). / Folder of the log on the SD card; Mojo checks it is writable. |
| `CHIMERA_REQUIREMENTS` | Pfad der `requirements.txt`, gegen die Mojo prüft, ob ein fehlendes Paket nachladbar ist (Vorgabe `/opt/chimera/source/requirements.txt`). / Path of `requirements.txt` used to decide whether a missing package can be reloaded. |
| `CHIMERA_WEB_MODULE` | Verzeichnis nachgelegter Web-Module (Vorgabe `/opt/chimera/web/module`). / Directory of add-on web modules. |
| `CHIMERA_SITZUNG_SOCKET` | Pfad des Sitzungs-Sockets (Vorgabe `/run/chimera/sitzung.sock`). / Session socket path. |
| `CHIMERA_HOME` | Datenverzeichnis des Agenten. / Agent data directory. |

### Für Tests / For tests

`CHIMERA_ROOT`, `CHIMERA_MANIFEST`, `CHIMERA_TESTDIR`: verschieben Wurzel,
Manifest und Testverzeichnis. / Relocate root, manifest and test directory.
