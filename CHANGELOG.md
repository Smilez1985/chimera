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
- **Die Kapsel (`chimera-neustart`, Modul 32) bleibt vorerst liegen.** Sie
  deckt den Fall ab, den die Sockets prinzipiell nicht können — ein
  **hängender** Dienst antwortet nicht und kann sich nicht selbst beenden.
  Gebaut und getestet (`test-neustart-knopf.sh` 24 ok, Gegenprobe 4/4), aber
  **bewusst nicht eingespielt**, bis entschieden ist, ob sie gebraucht wird.
- **Der Neustart-Knopf als Kapsel: ein Befehl je Dienst, im Binary verdrahtet**
  (smilez, 29.11.2026: *„der Button macht genau diesen Befehl … nicht möglich,
  das im laufenden Betrieb umzumappen"*). Neues Programm `chimera-neustart`
  mit **einkompilierter** Liste (`chimera`, `chimera-tor`, `chimera-runner`,
  `chimera-sohelper`); alles andere wird abgelehnt, **bevor** es etwas tut.
  Je Dienst ein eigener Unix-Socket (`/run/chimera/neustart/<dienst>.sock`,
  `0660 root:chimera-tor`): **die Verbindung ist der Befehl** — es wird nichts
  gesendet, nichts gelesen, kein Text ausgewertet. Der Befehl steht in der
  root-eigenen Unit und im Binary; kein `setuid`, kein `sudo`, kein Skript.
  Missbrauchsbremse ohne Zustandsdatei: `StartLimitBurst=3` je Minute.
  Argumentliste fest gebaut (`restart`, `--`, Name), `PATH` fest, `env_clear`.
  Belege: `cargo test chimera-neustart` 4 ok (exakte Liste, Präfix-Fall
  `chimera` ≠ `chimera-tor`, Semikolon/Zeilenumbruch/`--force` abgelehnt,
  Trennzeichen in der Argumentliste, fremder Name erreicht den Prozess nicht);
  `installer/tests/test-neustart-knopf.sh` 24 ok;
  `counter-check-neustart-knopf.sh` **4/4 rot** (ohne Programm trotzdem
  schreiben, weltweit offener Socket, Bremse auf 0, nicht idempotent).
  **Noch nicht angeschlossen:** der Knopf im Reiter „Status" und die Route
  `/api/status/neustart` sind gebaut, aber die Kapsel ist auf dem Gerät noch
  nicht eingerichtet (Modul 32 wird bewusst noch nicht eingespielt, solange
  die Frage „Sockets statt Kapsel" offen ist).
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
- **Der Reiter „Wahl" heißt „Modelle" und kann Ketten anlegen** (smilez,
  29.11.2026). Vorher ließ sich nur umsortieren und entfernen, was schon in
  `wahl.json` stand — ein neues Modell kam nur über `/model` im Telegram
  hinein. Neu: eine Kandidatenliste (alle Modelle der eingeschalteten
  Anbieter, der schon gewählte fehlt), ein „In die Kette"-Knopf, und gesendet
  wird immer die **ganze** Liste — ein Feld, ein Ort, keine Teilzustände.
  Dazu die **Suchquellen** als eigener Abschnitt: hinzufügen (`ollama`,
  `ddg`, `searxng:<adresse>`), entfernen, mit `POST /api/wahl/suche`.
  Geprüft wird in `daten::feld_wert_pruefen` — dieselbe Stelle wie bei der
  Kette; unbekannte Quelle, `searxng` ohne `http(s)://`, Doppelte und mehr
  als acht Quellen werden abgelehnt, der Text nennt das Erlaubte.
  Beleg: `cargo test chimera-tor` **585 ok** (neuer Test
  `suchquellen_werden_gesetzt_und_geprueft`, sechs Ablehnungsfälle);
  `tests/test_wahl_modul_js.py` **9 ok** (lädt die echte `wahl.js` in Node,
  prüft was gesendet wird); Gegenprobe
  `tests/gegenprobe_wahl_module.py` **4/4 rot** (gewähltes nicht gefiltert,
  nur der Zusatz gesendet, Quellen als Text, ausgeschalteter Anbieter
  mitgenommen).
- **Modul 29 setzt `temp_limit=75` in `config.txt`** (Entscheidung smilez,
  29.11.2026). Auf dem Pi stand seit mindestens 4.11. `temp_limit=65` unter
  „Overclock" — zu früh: bei 39 °C Ruhetemperatur begann die Drosselung
  unterhalb der Code-Schwellen (Überlagerung ab 60, eigener Zustand ab 80),
  das Gerät wurde also gedrosselt, bevor das Gesicht „heiß" zeigte. Der
  Schritt arbeitet **zeilenweise** (97-Zeilen-Datei mit Abschnitten), zählt
  nur aktive Zeilen (`#temp_limit=` ist ein Kommentar und bleibt), ersetzt
  genau eine, sichert vorher mit Zeitstempel, liest nach und ist idempotent.
  Fehlt die Zeile, wird sie angehängt (`manifest_line` → `neu:`, der
  allgemeine Rückbau entfernt sie); steht sie anders da, wird der Wert
  ersetzt und die **alte Zeile** als `zeile_getauscht` (`alt:…`) vermerkt —
  eine neue Manifest-Art, weil ein allgemeiner Rückbau die Zeile löschen und
  den alten Wert mitnehmen würde. Der Rückbau stellt genau diese Zeile
  wieder her, nie die Datei aus der Sicherung (sonst gingen spätere
  Änderungen des Nutzers verloren). Kein Neustart durch den Installer.
  Beleg: `installer/tests/test-temp.sh` 44 ok (inkl. Fehlereinspeisung:
  `write_atomic` schreibt „kaputt" → der Nachweis muss rc 1 melden),
  `counter-check-temp.sh` 7/7 rot (Kommentar zählt mit, mehrere Zeilen
  angefasst, ohne Sicherung, alter Wert nicht vermerkt, Anhängen ohne
  Vermerk, Nachweis abgeschaltet, Rückbau löscht statt wiederherzustellen).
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
- **Drei Rollen, drei Kennungen** (DESIGN, Regel „Drei Rollen", 28.11.2026).
  Der Agent hatte im Chat selbst gefunden, dass der Umbau vom selben Tag die
  Trennung nur verschob: der Befehlsläufer lief unter **derselben Kennung**
  wie der Chat (`chimera`). Jetzt gilt: **Denken/Dateien** (`chimera`),
  **Ausführen** (`chimera-run`), **Netz** (`chimera-tor`), **Schlüssel**
  (`chimera-sohelper`) — keine Kennung hat zwei Eigenschaften. „Ausführen"
  heißt dabei: starten, was das *Modell* gewählt hat; ein fest gebautes
  Kommando (ssh, git mit festem argv) fällt nicht darunter.
  Beleg am Pi: `run "id"` über den Runner → `uid=982(chimera-run)`; Socket
  `0660 chimera-run:chimera`; `run "cat …/sohelper/ssh/known_hosts"` →
  „Keine Berechtigung".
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
- **Prozesse beenden** — die zweite invasive Handlung der Speicherwacht
  (DESIGN: „pausieren, beenden oder nichts"). Werkzeug `prozess_beenden`:
  Freigabe je Ziel, Name aus `/proc/<pid>/comm`, dieselben Ausnahmen (PID 1,
  `chimera*`, `systemd*`, Kernel-Threads). **Erst SIGTERM, dann SIGKILL nach
  der Frist** (1–30 s, Vorgabe 5) — kein `kill -9` auf Verdacht. Die Antwort
  sagt, ob eskaliert wurde. Ein **Zombie zählt als tot**: ohne diese
  Unterscheidung meldete der Ausführer „lebt nach SIGTERM und SIGKILL noch",
  obwohl das Kind längst beendet war (am Pi gemessen).
  Beleg: `tests/test_prozess_beenden.py` 18 ok gegen den laufenden Ausführer,
  davon die Eskalation an einem Kind, das SIGTERM abweist (Frist wird
  abgewartet, `eskaliert: true`); `tests/gegenprobe_prozess_beenden.py` 3/3
  rot (Freigabe, Ausnahmen, sofortiges SIGKILL).
- **Warnton und LED rot bei knappem Speicher** (DESIGN: „Warnton, LED rot").
  Beim **Übergang** in den Zustand `speicher` — nicht bei jeder Messung —
  legt der Dienst die LED auf rot/pulsierend (neue Quelle `speicher`, Rang 95)
  und spielt drei kurze Töne über `aplay`. Beides darf scheitern, ohne die
  Warnung zu verlieren.
  Beleg: `tests/test_speicher_alarm.py` 10 ok (rote LED mit 20 s Laufzeit,
  drei Töne, genau EINE Meldung; ohne `aplay` bleibt die LED stehen).
- **Chimera kann Git und GitHub** (Entscheidung des Nutzers 27.11.2026: keine
  Deploy-Keys; derselbe Umfang wie beim Menschen). Ein Werkzeug `repository`
  mit **geschlossener** Aktionsliste: `status`, `diff`, `log`, `add`, `commit`,
  `push`, `klon`. Ausgeführt wird im **Gateway** — dort ist das Netz und das
  Token; der Agent hat beides nicht. Die Argumentliste wird gebaut, nie
  durchgereicht: kein `--force`, kein `-c`, kein Alias. Gepusht wird nur auf
  eigene Zweige — `main`, `master`, `entwicklung`, `develop` und `v*` sind im
  Code gesperrt. Commit über `-F` und eine Datei (mehrzeilige Nachrichten mit
  `-m` gehen verloren). Freigabe je Ziel (`repository` / Zweig) über die
  bestehende Mechanik; Pull Request und Issue über die REST-API, PRs nur gegen
  `entwicklung`. Der Arbeitsbaum ist `data/arbeit/repo` — nicht der Codebaum,
  der dem Installer gehört.
  Beleg: `cargo test -p chimera-tor` 575 ok, davon 8 neue (u. a. „ohne
  Freigabe wird nicht gepusht", „geschützte Zweige werden abgelehnt",
  „add und commit legen einen Commit an" mit mehrzeiliger Nachricht);
  `test_agent.py` 192 ok. Am Pi geprüft: `status` nennt den fehlenden
  Arbeitsbaum, `klon`/`push` ohne Token nennen den Grund, eine unbekannte
  Aktion wird abgewiesen.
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
- **`prozess_pausieren` hat endlich einen Aufrufer** (Befund 27.11.2026). Der
  Ausführer konnte die Operation seit dem 26.11. (`pausieren`, Freigabe je
  Ziel, Ausnahmen, `kill -STOP`/`-CONT`), die Freigabeliste kannte den Namen,
  die Speicherwacht baute einen Vorschlag — **gerufen hat es niemand**: kein
  Codepfad führte zu dieser Operation, das Werkzeug hing in der Luft
  („gebaut ist erst, wenn verdrahtet ist"). Jetzt gibt es das Agenten-Werkzeug
  `prozess_pausieren` (Ziel `pid:NNN`, `fortsetzen` ja/nein). Ohne
  angenommenen Vorschlag antwortet der Ausführer `nicht_freigegeben` — das ist
  der Normalfall, kein Fehler.
  Beleg: `tests/test_prozess_pausieren.py` 18 ok (gegen den **laufenden**
  Ausführer, nicht gegen eine nachgebaute Prüfung): Freigabe je Ziel,
  Ausnahmen (`chimera*`, `systemd*`) auch **mit** Freigabe, Zielformat
  (`ziel_fehlt`, `ziel_ungueltig`, nackte Zahl, `prozess_weg`), und `-CONT`
  so geschützt wie `-STOP`. Ob ein Prozess wirklich steht, wird an seiner
  Arbeit gemessen (ein Kindprozess schreibt im Takt), nicht am Rückgabetext.
  Unter PRoot kommt `SIGSTOP` nicht an — das erkennt der Test an einer Probe
  und zählt die Wirkung als „nicht messbar" (am Pi läuft dieselbe Prüfung
  vollständig). `tests/gegenprobe_prozess_pausieren.py` 4/4 rot: jede der vier
  Zusagen einzeln aus dem Quelltext entfernt und neu gebaut.
- **Werkzeug `prozess_pausieren`** (smilez 26.11.2026: *„invasive Eingriffe nur
  auf Rückfrage und Freigabe durch HITL"*). Der Ausführer nimmt `ziel: "pid:NNN"`
  und optional `fortsetzen=true` (SIGCONT). Reihenfolge: **Freigabe fragen →
  Name aus `/proc/<pid>/comm` → Ausnahmen prüfen → erst dann `kill`**. Abgelehnt
  werden PID ≤ 1, `systemd*`, `chimera*` (Selbst-Pausieren hilft niemandem),
  `kworker*/kthreadd*/ksoftirqd*` und PIDs ohne Namen — jeweils mit lesbarem
  Grund. `speicherwacht::darf_pausieren()` prüft dieselben Regeln vor jedem
  Vorschlag (3 Tests).
  Freigabe-Modus auf Wunsch von smilez auf `offen_nach_vorschlag` gesetzt
  (27.11. 00:25) — die Wacht legt seither **einen** Vorschlag mit Ziel und
  Begründung ab und führt weiterhin **nichts** aus; die Annahme entscheidet der
  Nutzer. Die vorherigen Abbrüche waren ein fehlendes `flush()` in meinem
  Messclient, kein Fehler des Dienstes (Lehre in der ROADMAP).
- **`rgb565` im Gateway** (smilez 26.11.2026: *„alles nach Rust und Python ganz
  weg"*): Op `rgb565` rechnet rohe RGB-Bytes in RGB565 (0,85 ms je Panel,
  gemessen; 8 Tests). Der Weg vom Agenten dorthin ist **gemessen und verworfen**:
  35 ms je Bild über den Socket (11 ms Lesen, ~24 ms base64) — bei 15 Bildern/s
  unbrauchbar. numpy bleibt deshalb im Agenten, bis der Zeichenpfad ganz nach
  Rust wandert (ROADMAP).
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
- **Der Reiter „Telegram" startet das Gateway nach dem Speichern selbst neu**
  (smilez 25.11.2026: *„nach Auswahl speichern sollte der benötigte Gateway
  Neustart automatisch stattfinden, geht ja fix … danach sollte die Seite neu
  laden"*). `web.rs: neustart_anfordern()` — Antwort zuerst, dann nach 1,5 s
  `exit(3)`; `Restart=on-failure` holt den Dienst nach 5 s zurück (Code 2 ist
  von der Wiederholung ausgenommen). Die Seite sagt es an und lädt nach 4 s
  neu. Ausgelöst von Token ablegen, Positivliste speichern und Löschen.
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
- **Die Bildrate wird einmal je Minute gemeldet** (Befund aus einer Antwort
  des Modells im Web-Chat, 16.11.: *„Der Dienst selbst ist der Stromfresser,
  37,2 % CPU im Schnitt"*): Die Zahl stimmte, die Erklärung nicht. Gemessen
  am Pi über sechs Stunden: Dienst-CPU 7.301 s von 21.600 s (34 %), davon
  **6.571 s im Renderer-Faden (90 %)**; im Ruhezustand sind es 10 % eines
  Kerns bei ~2 Bildern/s, 38,6 °C, keine Drosselung, 0 `ERROR`/`WARN` im
  Journal. Der Unterschied zwischen Ruhe und Mittel kommt aus den Phasen
  voller Rate — und die waren unsichtbar, weil die Bildrate nur auf `DEBUG`
  stand. Neu: alle sechs 10-Sekunden-Fenster eine INFO-Zeile
  `Bilder: 1.9/s (Ruhe), 38 C, Mood IDLE, Pegel 0.00` mit Rate, Grund und
  gehörtem Pegel (`smooth_loud > 0,02` ist eine Bedingung für die volle
  Rate). Bildrate, Schwellen und Ruhewert bleiben unverändert — eine
  Optimierung ohne diese Messung wäre Raten, und die Vermutung „15 fps laufen
  den ganzen Tag" war falsch (in Ruhe zeichnet der Renderer mit 2/s).
  `tests/test_bildrate.py` 35 ok, `tests/gegenprobe_bildrate.py` 10/10 rot
  (neu: `meldung-nie-auf-info`, `meldung-ohne-grund`).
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
- **Sprache Deutsch/Englisch** im Reiter Einstellungen (smilez 15.11.):
  Die Wahl liegt in `localStorage` (`chimera.sprache`), übersetzt sind die
  **Hülle** (Anmeldung, Abmelden, Warnstreifen) und die Reiterbeschriftung
  aus den Manifesten. Die Texte in den Modulen folgen später (ROADMAP).
  Ein Neuladen genügt; kein Endpunkt, keine Ablage, kein Neustart.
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
- **Das Nachtfenster steht wieder im Avatar-Reiter** (Schalter, Zeiten,
  Helligkeit tags/nachts) — der erste Wurf hatte die ganze Bildschirmkarte in
  die Einstellungen gezogen; dort bleiben nur Kontrast und „Helligkeit jetzt“.
- **Reiter „Einstellungen" (⚙️, vor „Abmelden")** (15.11.2026, Auftrag smilez:
  *„Kontrast und Helligkeit des Displays sowie jeweilige Lautstärke + mute /
  unmute von Mic und Soundausgabe … in einem eigenen Reiter ‚Einstellungen'
  … dort soll auch ein ‚Kennwort ändern' Button sein"*): Bildschirm (Kontrast,
  Helligkeit tags/nachts, Nachtfenster), Mikrofon und Tonausgabe (an/aus,
  Lautstärke 0..100) und Kennwortwechsel in einem Modul. **Keine dritte
  Ablage:** Die Bildschirmwerte gehen über dieselbe Op `avatar_setzen` in
  `einstellungen/avatar.json` (sie sind aus dem Avatar-Reiter **umgezogen**,
  nicht kopiert), Audio über die neue Op `audio_setzen` an den `AudioSchalter`
  des Dienstes, das Kennwort schreibt das Gateway selbst. Neue Rechte
  `einstellungen-lesen`/`-schreiben`, Routen `GET /api/einstellungen/stand`
  und `POST /api/einstellungen/{display,audio,passwort}`.
  **Lautstärke einstellen ist nicht schalten:** Im Aus bleibt der eingestellte
  Wert gemerkt und sichtbar („aus · 80 % gilt beim Einschalten"); im An wird
  am Regler gemessen, nicht aus der Ablage geraten.
  **Kennwortwechsel** prüft altes Kennwort, Länge (≥ 8) und Gleichheit, legt
  den neuen Hash ab und **prüft nach**, was in der Datei steht; andere offene
  Anmeldungen werden abgemeldet, die eigene bleibt. Steht der Hash in der
  `.env`, wird mit 409 auf `web-passwort` verwiesen (er gewänne beim Neustart).
  **`AudioSchalter`**: `lautstaerke()`, `lautstaerke_setzen()`, `als_json()`.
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
- **Nachtfenster und Helligkeit** (15.11.2026, Nachtrag auf smilez' Hinweis
  *„Einstellmöglichkeiten … wie Haare, Tag/Nacht Zeit"*): `helligkeit_tag`
  (0..255, Vorgabe 255), `helligkeit_nacht` (Vorgabe 80), `nacht_von` /
  `nacht_bis` (`HH:MM`, Vorgabe 22:00/06:00) und der Schalter `nacht_dimmen`.
  Der Schalter ist **standardmäßig aus** — ein Gerät, das über Nacht von
  selbst dunkler wird, ohne dass es jemand bestellt hat, sieht wie ein Defekt
  aus. Der Renderer liest die Werte über `get_display()`, das
  `_apply_brightness` schon immer fragte; das Gateway reicht dafür auch
  Wahrheitswerte durch.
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
- **Wrap-up-Runde und Deckel 30** (15.11.2026, DESIGN Muster 5): `max_turns`
  stand auf 8 — 8 Umläufe × 3 Werkzeuge = höchstens 24 Aufrufe, während die
  Schleifenbremse erst ab 10 **gleichen** Aufrufen warnt: die Sicherung war
  im Normalfall toter Code, der Deckel begrenzte die Arbeit. Jetzt
  `MAX_UMLAEUFE = 30` (über der Warnschwelle, weit unter den 200 von
  OpenMinis) und eine **Wrap-up-Runde** ohne Werkzeuge am Deckel, die nicht
  als Umlauf zählt: der Lauf endet mit einem Ergebnis statt mit „Ich komme
  hier nicht weiter."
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
- **Jeder Werkzeugaufruf steht im Protokoll** (15.11.2026, Auftrag smilez
  „ein tooluse sollte geloggt werden"): Bis hierher stand im Dienstprotokoll
  nichts darüber, ob ein Aufruf ausgeführt wurde — „es sagt was es tut, aber
  nichts passiert" war nur durch Lesen der `verlauf.jsonl` zu prüfen. Die
  Schleife loggt jetzt je Aufruf Werkzeug, Argumente (gekürzt), Dauer, Länge
  und Anfang des Ergebnisses, dazu jede Runde mit nativen Aufrufen und jeden
  verworfenen Textaufruf.
- **Eigene Moods, die der Agent selbst anlegt** (DESIGN 3.3b, 14.11.2026):
  `src/chimera/mood/ablage.py` und die Werkzeuge `mood_anlegen` /
  `mood_entfernen`. Der Agent leitet einen Ausdruck von einem vorhandenen
  ab (`von`) und/oder ändert Felder (`felder`, JSON), alles geht durch
  `safe_validate` (Regel 2), wird mit Herkunft `generated` in
  `<CHIMERA_HOME>/moods.json` gespeichert (atomar) und übersteht den
  Neustart. Grenzen an einer Stelle: Name `A-Z 0-9 _ -` bis 24 Zeichen,
  **eingebaute Ausdrücke werden weder überschrieben noch gelöscht**,
  Obergrenze `Registry.capacity` mit `prune` (Eingebautes nie), Felder
  höchstens 6 Ebenen tief. In der Datei stehen **nur die eigenen** Moods
  (`to_json(nur_eigene=True)`) — sonst entstünde eine zweite Kopie der
  eingebauten, die eine spätere Paketfassung überschriebe. `Registry` hat
  dafür `remove()` bekommen; `app._try_face` lädt zwei Quellen in fester
  Reihenfolge (mitgeliefert, dann eigen) und meldet den Bestand in der
  Statuszeile; eine kaputte eigene Datei ist ein Befund, kein Startabbruch.
  Tests: `tests/test_mood_ablage.py` 51 ok (inkl. Verdrahtung über
  `app._try_face`), `tests/gegenprobe_mood_ablage.py` **10/10 rot**.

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

- **Lebenszeichen an systemd** (Regel „Lebenszeichen", 14.11.):
  `src/chimera/lebenszeichen.py` schickt `READY=1` und alle 10 s
  `WATCHDOG=1` aus einem **eigenen Faden**; der Hauptfaden bzw. ein Turn darf
  `busy(zweck, sekunden)` anmelden (Turn: 300 s, die Zeitgrenze des
  Gateway-Aufrufs). Bleibt der Fortschritt länger als 90 s aus (plus 30 s
  Zuschlag auf eine laufende Frist), wird **kein** Schlag mehr geschickt —
  systemd startet neu, Mojo sagt danach warum. Entschieden wird auf
  `time.monotonic()` (keine Neustarts durch ZeitSprünge), die Frist steht
  zusätzlich als Unix-Zeit in `state/lebenszeichen.json`. Ohne
  `NOTIFY_SOCKET` läuft der Dienst weiter **und meldet**, dass der Watchdog
  nicht greift. Unit: `Type=notify`, `NotifyAccess=all`, `WatchdogSec=30`
  (Abweichung: `Restart=on-failure` bleibt, damit ein gewolltes Ende nicht
  wieder hochkommt — im DESIGN begründet). Tests: 32 ok, zwei Verfälschungen
  (`--gegenprobe`, `--gegenprobe=busy`) werden rot.

- **Status-Werkzeug für den Agenten** (Regel 5m, 14.11.): neue Gateway-Op
  `status_lesen`, die **dieselbe** `status::sonden()`-Liste abfragt wie die
  Web-Route (`/api/status/messwerte`) — eine Rechnung, zwei Türen. Das
  Werkzeug `status` (`agent/tools.py`) schickt nur die Op, formatiert die
  Zeilen nach Gruppen und benennt Warnstufen; „nicht lesbar" bleibt „nicht
  lesbar" und wird nicht zu 0. Kein neues Recht, kein Netz, kein root.
  Deckt Temperatur, Takt, Last, Speicher, Platte, Laufzeit und Dienstzustand
  ab. Tests: Verdrahtungstest in `dienst.rs` (Op liefert die Zeilen der
  Sonden-Liste, alle Felder gesetzt), Agent-Test 141 ok (11 neue Punkte),
  neue Gegenprobe `tests/gegenprobe_status_werkzeug.py` (5 Mutationen, alle
  rot). `test_agent.py` prüft jetzt auch über `CHIMERA_SRC` eine Kopie, damit
  Mutationen ohne Eingriff in den echten Baum laufen.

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
- **Attrappen für Browser-Tests** (`tests/attrappen/`): `sitzung_stub.py`
  spricht das Sitzungsprotokoll (`anmelden`/`frage`/`sitzungen`/`lesen`) auf
  einem Unix-Socket, protokolliert jede Frage als JSON-Zeile und antwortet im
  Strom; `ollama_stub.py` liefert `/api/tags` und `/api/show` mit zwei
  Chat-Modellen, einem Vision- und einem schweigenden Modell; und
  `telegram_stub.py` beantwortet `getMe`, `getUpdates`, `sendMessage` und
  `sendChatAction`, sodass die Telegram-Tür über
  `CHIMERA_TELEGRAM_API` ohne Token und ohne Netz läuft. Damit lässt sich die
  Oberfläche ohne Gerät und ohne echten Anbieter durchklicken — erstmals für
  die drei Auswahlfelder und den `/modell`-Befehl genutzt
  (`docs/messungen/2026-11-14-chat-wahl.md`).
- **Erstes Passwort beim Anmelden** (Entscheidung smilez 14.11.): Ist kein
  Passwort gesetzt, startet die Oberfläche und zeigt **nur** die Seite zum
  Anlegen (mindestens 8 Zeichen, zweimal) — alles andere antwortet `409`.
  Der Hash liegt in `state/web/passwort-hash` (0600, neue Ablage in
  `ReadWritePaths`); ein Hash in der `.env` gewinnt. Danach gilt das Passwort
  für jede Anmeldung; vergessen ⇒ `sudo /opt/chimera/bin/web-passwort` auf
  dem Gerät (die Login-Seite sagt es). Ein einmaliger Einrichtungs-Code war
  gebaut und ist auf Wunsch wieder **entfernt** — umständlich, und der Weg
  auf dem Gerät ist ohnehin da. Tests: 5 neue in `web::tests`
  (ohne Passwort 409, zu kurz/ungleich abgelehnt, Hash abgelegt und Login
  danach, zweites Anlegen 409).
- **Web-Modul „Anbieter"** (14.11., aus der Frage „wo trage ich den
  DeepSeek-Schlüssel ein?"): Liste aller Anbieter mit Typ, Adresse und ob ein
  Schlüssel hinterlegt ist; Formular zum Anlegen und Ändern (Typ `deepseek` /
  `ollama` / `anthropic`), Feld **Schlüssel** (Passwortfeld) mit Knopf
  „Schlüssel setzen", Entfernen mit Rückfrage. Der Wert geht über
  `/api/anbieter/schluessel` an das Gateway, landet als 0600 in
  `config/geheim/<id>` und kommt in keiner Antwort zurück — das Feld wird
  nach dem Setzen geleert. Am laufenden Gateway im Browser durchgespielt:
  Anbieter angelegt, Schlüssel gesetzt, Datei 0600, Modellabfrage nutzt ihn
  sofort (401 bei Attrappe), ohne Neustart. Damit ist die Frage
  „Copy&Paste in der Oberfläche?" mit Ja beantwortet.
- **Guthaben je Anbieter** (Auftrag smilez 13.11., zweiter Punkt der
  Reihenfolge): neues Gateway-Modul `quota.rs`. Ein Adapter je Typ
  (`deepseek` → `GET /user/balance`, `ollama` → kein Guthaben nötig, alles
  andere → **kein Abruf mit Grund**, für `anthropic` mit Link zur Abrechnung
  statt einer erfundenen Zahl). Je **Währung ein eigener Pool** (nie
  umgerechnet, nie summiert), **Herkunft** immer mitgeliefert (`quelle`,
  `belegtheit`, `endpunkt`, `geholt`), aktive Abfrage höchstens alle 10 min,
  ältere Stände als `veraltet` gezeigt, `Retry-After` bindet auch den Knopf.
  Ablage `state/quota/<id>.json` (0600, Regel 5t — Installer und
  `ReadWritePaths` nachgezogen). Op `quota_lesen`, Web-Modul **„Konten"**
  (Karte je Währung, „Neu holen") über `/api/quota/lesen` und
  `/api/quota/erneuern` (Erneuern verlangt `anbieter-schreiben`).
  **Natives Agenten-Werkzeug `guthaben`** (`ToolSpec` + Schema, Aufruf über
  `tool_calls`, kein Text-Protokoll): ruft `op: quota_lesen` und formuliert
  einen Satz je Anbieter — Beträge mit Komma, je Währung einer, „veraltet,
  Stand vor 2 Stunden", ohne Zahl den **Grund** statt `0`. Damit ist die
  Frage auch über PTT/TTS beantwortbar. Tests: cargo 439 (14 neue),
  `test_agent` 122 (19 neue), `rust/gegenprobe-quota.sh` 10 Mutationen,
  `tests/gegenprobe_guthaben.py` 5 Mutationen (alle rot). Auch ein
  **Fehler** bremst: `Retry-After`, sonst 60 s Abstand — sonst fragte jede
  Aktualisierung den Anbieter erneut; die Ursache bleibt dabei sichtbar
  (`letzter_fehler` in der Ablage).
- **DeepSeek als Anbieter** (Auftrag smilez 13.11.): neues Gateway-Modul
  `deepseek.rs` (OpenAI-kompatible API, `POST /chat/completions`, `GET /models`).
  `dienst::anbieter_finden` liefert `(typ, adresse)` und verteilt Chat und
  Modellliste daran — ein Typ ohne Modul (`anthropic`) wird benannt, nicht
  geraten. Behandelt die belegten Eigenheiten: Denktext in
  `message.reasoning_content` neben `content` (nur gedacht ⇒ `nur_gedacht`),
  `thinking`/`reasoning_effort` nur auf Auftrag (`denken`), `tool_choice:
  "required"` fällt im Denkmodus weg und wird als `werkzeug_wahl_ignoriert`
  gesagt, `stream_options.include_usage` plus eigener **SSE**-Sammler
  (`: keep-alive` und `usage: null` werden toleriert), `frequency_penalty`/
  `presence_penalty` gar nicht erst mitgeschickt, Fehler mit eigenen Codes
  (`schluessel_falsch` 401, `kein_guthaben` 402, `parameter_falsch` 422,
  `ausgelastet` 429). Werkzeugaufrufe kommen in der neutralen Form des
  Agenten (`name`/`argumente`) heraus, Argumente aus dem JSON-**Text** gelesen.
  Schlüssel: Ablage der Oberfläche (`config/geheim/<id>`) vor
  `DEEPSEEK_API_KEY`; fehlt er, `nicht_eingerichtet` mit Klartext, bevor
  etwas geschickt wird. Tests: cargo 422 (24 neue), `dienst`-Verdrahtung
  (Chat, Modelle, ausgeschalteter Anbieter, fremder Typ), Gegenprobe
  `rust/gegenprobe-deepseek.sh` mit 11 Mutationen (alle rot). Am Gerät
  gemessen (`docs/messungen/2026-11-13-deepseek.md`): 401 wird als
  `schluessel_falsch` gemeldet, der Ollama-Weg bleibt unverändert; der
  Erfolgsfall fehlt noch (kein echter Schlüssel). Der Agent fragt selbst
  noch `ollama` — die Auswahl dort steht in der ROADMAP.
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
- **Die Erinnerung klingelt am Gerät** (13.11., gemessen am `chimera-pi`,
  Stand `3259b5b`): Freigabe `ssh` über den Socket geöffnet
  (`erinnern_alle: 60`) → drei Töne im Abstand von 61 s im Journal
  („Erinnerung: ssh ist offen.“), `aplay -q -D default` spielt über die
  ALSA-Karte `whisplaysound` (keine Warnung), danach geschlossen → **2 min
  Ruhe**. Die Datei ist 15 920 Byte, 0,18 s, 44,1 kHz. Damit ist auch die
  Gruppe geklärt: `sudo -u chimera` allein scheitert („Cannot get card index
  for whisplaysound“), die Unit hat aber `SupplementaryGroups=audio spi gpio`
  — der Dienst darf spielen.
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
- **„Eintrag bestätigen" über die Oberfläche belegt** (13.11.): Der ganze
  Aufnahme-Weg ist in der Sandbox gegen einen echten `sshd` und den echten
  Ausführer gefahren — Formular „zur Aufnahme anlegen", Passwortfeld, „Jetzt
  aufnehmen" (Fingerabdruck und `authorized_keys`-Zeile erscheinen), „Eintrag
  bestätigen" schreibt (`brauchbar: true`), das Passwort ist danach aus der
  Ablage weg. Festgenagelt in
  `web::tests::die_bestaetigung_nach_der_aufnahme_macht_den_eintrag_brauchbar`;
  Gegenproben von Hand, beide rot (Hostschlüssel aus der Bestätigung ignoriert
  bzw. `brauchbar()` ohne Fingerabdruck).
- **Die Aufnahme läuft am Gerät** (13.11., chimera-pi): gegen einen
  temporären Nutzer `sshtest` auf 127.0.0.1 durchgespielt — Host zur Aufnahme
  angelegt, Passwort über `--geheim-ssh` abgelegt (nie angezeigt), Aufnahme
  meldet `ok` mit Fingerabdruck `SHA256:RRE73…`, die Zeile
  `restrict ssh-ed25519 … chimera:sshtest-lokal` steht in
  `/home/sshtest/.ssh/authorized_keys` (`~/.ssh` 700, Datei 600), das
  Passwort ist aus der Ablage verschwunden, nach der Bestätigung läuft
  `op: ssh` über den Schlüssel (`id -un` → `sshtest`, Exitcode 0).
  Aufgeräumt: Nutzer (`userdel -r`), Schlüsselpaar, Host-Eintrag und
  Freigabe sind wieder weg. **Zwei Gerätebefunde dabei** (beide unten unter
  „Behoben"): der laufende Ausführer war eine alte Fassung, und das Gateway
  kam nicht an dessen Socket.
- **Die Aufnahme eines Hosts ist gebaut** (13.11. nachts): `op: ssh_aufnahme`
  (Gateway) + `ssh_aufnahme` im Ausführer. Ablauf in einem
  Verbindungsaufbau: Passwort-Anmeldung ohne TTY (`SSH_ASKPASS` +
  `SSH_ASKPASS_REQUIRE=force`, Helfer als 0700-Wrapper im Arbeitsordner, weil
  `ssh` ihm nur den Prompt als Argument mitgibt), Schlüsselpaar **im
  Ausführer** erzeugen (ed25519, 0600, privater Teil bleibt dort), **eine**
  `authorized_keys`-Zeile aufs Ziel (`mkdir -p ~/.ssh`, `chmod 700`, `grep
  -qxF … || printf … >>`, `chmod 600` — sonst nichts), Hostschlüssel aus der
  eigenen `known_hosts` erfassen, Fingerabdruck im Gateway rechnen,
  **Passwortdatei und Passwort in der Ablage löschen**.
  Ein Host kann dafür ohne Hostschlüssel angelegt werden (`"aufnahme": true`);
  er bleibt `brauchbar: false`, bis der Nutzer im Modul bestätigt — die
  Aufnahme schreibt selbst nichts in die Tabelle.
  **Am echten sshd belegt** (Sandbox, eigener sshd 127.0.0.1:2225, Nutzer
  mit Passwort): Aufnahme meldet `ok`, die Zeile steht als
  `restrict ssh-ed25519 … chimera:lokal` in `~/.ssh/authorized_keys`, das
  Passwort ist aus `config/geheim/ssh/` verschwunden, und nach der
  Bestätigung läuft `op: ssh` über den Schlüssel („per-schluessel",
  Exitcode 0). Tests: cargo 365 (21 in `ssh`), sohelper 18 (8 in `ssh`),
  Gegenprobe `rust/gegenprobe-ssh.sh` 23/23 rot.
- **Geheim-Ablage für die Aufnahme** (12.11., erster Schritt der Host-Aufnahme):
  `config/geheim/ssh/<host>` (0600, `chimera-tor`), geschrieben über
  `chimera-tor --geheim-ssh <host>` (Passwort von stdin, **ohne Echo** am
  Terminal, nie als Argument) und löschbar mit `--geheim-ssh-weg <host>`.
  Damit gibt es einen Weg, ein Passwort abzulegen, der **nicht** durch den
  Chat geht: der Agent kann `config/` nicht lesen, und die Ausgabe nennt nur,
  *dass* etwas steht, nie den Wert. `geheim::vorhanden` ist die einzige
  Auskunft, die eine Oberfläche zeigen darf. Im Modul **„Fernzugriff"** gibt
  es dafür ein Passwortfeld je Host (`POST /api/ssh/geheim`, Recht
  `ssh-schreiben`): der Wert geht **nur** dorthin, wird nie zurückgegeben und
  nie angezeigt — die Anzeige nennt nur „hinterlegt" und bietet „Passwort
  löschen". So kommt das Passwort in die Ablage, ohne durch den Chat zu gehen.
  Am eigenen Gateway durchgespielt: Datei 0600, Antwort ohne Wert, Anzeige
  mit `geheim: true`, Löschen räumt sie weg.
  **Neue Regel im DESIGN: „Aufnahme eines Hosts: das Passwort einmal, der
  Schlüssel danach"** — samt der Begründung, warum Maskieren im Prompt
  **nicht** reicht (wer maskiert, muss das Geheimnis vorher kennen; Zusammen-
  fassungen sind verlustbehaftet; der Rückweg hält den Klartext im Speicher;
  als Agent-Werkzeugargument wäre es im Modellkontext). Maskieren bleibt als
  zweites Netz für Unfälle, nicht als Mechanismus.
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
- **Fernausführung über `ssh` — gebaut und am Ziel belegt** (12.11.):
  `{"op":"ssh","host":"…","befehl":"…"}` im Gateway. Reihenfolge ist die
  Zusage: Host-Tabelle (was nicht drinsteht oder nur ein Vorschlag ist, gibt
  es nicht) → Freigabe auf `user@host` **vor** dem Verbinden → **das Gateway
  öffnet die TCP-Verbindung** → der offene Socket geht per `SCM_RIGHTS` an
  den Ausführer (`gemein::fdpass`, neue Abhängigkeit `libc`). Der Ausführer
  bekommt **kein `argv`**: er baut aus dem Auftrag genau eine Kommandozeile
  (`-T`, `BatchMode`, `StrictHostKeyChecking=yes`, eigenes `known_hosts`,
  `ProxyUseFdpass=yes`, `-i <schlüsselname>`, `-l`, `-p`, Ziel, `--`, Befehl
  als **ein** Argument) — `-D`/`-L`/`-R`/`-A`/freies `-o` haben keinen Platz,
  an dem sie stehen könnten, und sind als Test festgenagelt. Das Kind bekommt
  keine Umgebung (`env_clear`), nur `PATH`. Neues Programm
  **`chimera-fdpass`**, das die Verbindung abholt und an `ssh` weiterreicht;
  `ssh` selbst bleibt ohne Netz (Unit unverändert).
  **Am echten sshd belegt** (Sandbox, OpenSSH 9.9): Host über das Gateway
  eingetragen, ohne Freigabe `ssh_gesperrt`, mit Freigabe läuft der Befehl auf
  dem Ziel („hallo-vom-ziel", Exitcode 0), Protokoll und `known_hosts`
  geschrieben, `id -un` auf dem Ziel `root`.
  **Zwei Messungen haben den Entwurf korrigiert** (in DESIGN benannt):
  `ssh` schließt im Proxy-Kind alle Deskriptoren ab 3 (ein geerbtes `fd 3`
  ist dort zu), und die Rückgabe ist `SCM_RIGHTS` über stdin, kein Text
  `fd <n>`. Deshalb der Übergabe-Socket; „ein ssh zur Zeit" schützt ihn.
  Installer: neues Binary `chimera-fdpass` (dritte Art in `binary.sh`,
  `binary-ablegen.sh`, `rust.yml`), Ordner `ssh/keys` (0700) beim Ausführer.
  Agent: Werkzeug `ssh` (`{host, befehl}`). Tests: cargo 356 (17 in `ssh`),
  `chimera-sohelper` 22 + 15 (5 in `ssh`), `test_agent` 103, Gegenprobe
  `rust/gegenprobe-ssh.sh` 19/19 rot.
- **Host-Tabelle der Fernausführung** (12.11., erste Stufe von „fernausführen
  über `ssh`"): `rust/crates/tor/src/ssh.rs` hält die eine Wahrheit darüber,
  welche Hosts es gibt — Adresse, Nutzer, Port, Schlüssel**name**, Rechte je
  Host (`force`/`rbash`/`voll`, Vorgabe `force`, unbekannter Wert wird
  abgelehnt, nicht ausgelegt), Herkunft. Ein Eintrag **wirkt** nur mit
  `herkunft: nutzer` **und** bestätigtem Hostschlüssel; der Fingerabdruck
  (`SHA256:…`) wird aus dem Blob **gerechnet**, nicht vom Aufrufer
  übernommen, und die `known_hosts`-Zeile entsteht aus der Tabelle (bei
  Port ≠ 22 als `[adresse]:port`). Ein Vorschlag des Agenten (`ssh_vorschlag`)
  legt nur an, ändert nie und ist nie brauchbar — auch nicht, wenn jemand von
  Hand einen Schlüssel nachträgt. Adresse oder Port ändern heißt: neuer
  Hostschlüssel. Pflege über das Web-Modul „Fernzugriff" (Rechte
  `ssh-lesen`/`ssh-schreiben`), Ops `ssh_hosts`/`ssh_host_setzen`/
  `ssh_host_loeschen`; Ablage `config/ssh/` steht jetzt in `ReadWritePaths`
  und in `gateway_ablagen` (Regel 5t, sechs Ablagen). Tests: 15 in `ssh`,
  Web-Modultests, `tests/test_ablagen_wirksam.py` grün; Gegenprobe
  `rust/gegenprobe-ssh.sh` 10/10 rot. Dazu das Agenten-Werkzeug
  `ssh_vorschlag` (`{host, adresse, nutzer, port?, notiz?}`) — mehr darf der
  Agent nicht: kein Ändern, kein Bestätigen, kein Löschen, keine Optionen,
  kein `argv`; `test_agent.py` 8 Proben (Port als Zahl oder klarer Satz,
  Ablehnung mit Grund).
  **Bewusste Abweichung, benannt:** den Hostschlüssel liest heute der Nutzer
  ein (`ssh-keyscan`), nicht das Gateway — das Lesen braucht einen
  SSH-Schlüsselaustausch und gehört zu `op: ssh` (ROADMAP).
- **Regel „Jedes Werkzeug bekommt nur seine Rechte"** (Vorgabe smilez
  12.11.: Child-Prozesse mit genau den benötigten Rechten): Ein
  Werkzeugaufruf erhält die Rechte **seiner Fähigkeitsklasse**, und die
  Grenze setzt das Betriebssystem, nicht das Programm — drei Schichten
  (eigener Prozess/Nutzer je Klasse, Netz/Ordner/Speicher in der Unit, feste
  Form des Aufrufs ohne Shell). Berechtigung ist eine **Klasse**, nicht ein
  Aufruf: dauerhafte Units je Klasse, flüchtige Unit nur dort, wo das Ziel
  erst im Aufruf feststeht (`ssh`). Dazu die Bauanlage für die
  **Fernausführung**: `ssh` geht durch das Gateway (kein SSH-Client im
  Gateway-Prozess), Host-Tabelle, feste `argv` ohne `-D`/`-L`/`-R`/`-A`/
  das Gateway öffnet die Verbindung und reicht den **Deskriptor** per
  `SCM_RIGHTS` an den Ausführer (`ssh` mit `ProxyUseFdpass=yes`, bleibt ohne
  Netz), Schlüsseldateien beim Ausführer, Tabelle im Gateway,
  Hostschlüssel-Pin. Die flüchtige Unit mit `IPAddressAllow` war der erste
  Entwurf und ist verworfen (sie gäbe ssh selbst Netz, und `systemd-run` aus
  dem Gateway bräuchte dbus/polkit-Rechte).
  Entschieden (12.11.): Host-Tabelle pflegt ein **Web-Modul**, der Agent
  darf **vorschlagen** (`herkunft: vorschlag`, wirkt erst nach Bestätigung);
  die **Rechte je Host** stehen in der Tabelle — `force` (Vorgabe,
  `ForceCommand`), `rbash`, `voll`. **Nachtrag:** Gebaut ist es inzwischen —
  Host-Tabelle (`173d58b`) und Verbindung über den Deskriptor (`bbb8e1d`),
  siehe die beiden Einträge weiter oben; der Freigabe-Eintrag `ssh` hat damit
  seinen Aufrufer.
- **`web_abruf` — eine Adresse holen, aber nur mit Freigabe** (DESIGN 5r,
  **Stufe 2** der Regel „Freigabe je Werkzeug auf Zeit“, 12.11.):
  `op: web_abruf` und das Agenten-Werkzeug `web_abruf`
  (`rust/crates/tor/src/abruf.rs`, `agent/tools.py`). Die Positivliste der
  Ziele ist **kein zweiter Ort**, sondern `positiv` im Freigabe-Zustand: vor
  dem Verbinden fragt das Gateway `freigaben::pruefen`, Ablehnung kommt als
  `abruf_gesperrt` mit Werkzeug, Ziel und Grund und steht im Protokoll. Nur
  `http`/`https`, nur GET, nur Text (`text/*`, `application/json`,
  `application/xhtml+xml` — sonst wird der Typ genannt und nichts
  ausgeliefert); höchstens 3 Umleitungen und **jede erneut geprüft**;
  **eigene Adressen** (Loopback, private Bereiche, `localhost`, `*.local`)
  gehen nur durch, wenn der Name ausdrücklich in `positiv` steht — sonst
  wäre die Web-Oberfläche des Gateways selbst erreichbar. Frist 20 s,
  höchstens 2 MB gelesen, 4.000 Zeichen zurück (`gekuerzt: true` sagt es),
  nichts auf Platte. Der Agent filtert nichts vor und lädt nichts nach: er
  fragt und bekommt Ja oder Nein mit Grund. Tests: 10 in `abruf` (Zerlegen
  und Ablehnungen, eigene Adressen, Textarten, ohne Freigabe wird **nicht**
  geholt, offen sperrt eigene Adressen, Holen und Kürzen gegen einen echten
  kleinen Server, Nicht-Text, Umleitung ohne Ziel, Umleitung auf fremden
  Host, abgelaufene Zeitfreigabe), 6 in `test_agent`; Gegenprobe
  `rust/gegenprobe-abruf.sh`: 7 Verfälschungen, alle rot. Lokal am eigenen
  Gateway belegt: ohne Freigabe `abruf_gesperrt`, nach Zeitfreigabe die Seite
  geholt, eigene Adresse abgelehnt, vier Zeilen im Freigabe-Protokoll.
  **Am Gerät belegt** (Stand `25e56b8`, 13 Module ohne Fehler): ohne Freigabe
  `abruf_gesperrt` für `example.com`, eigene Adresse `127.0.0.1` abgelehnt
  („eigene Adresse“ im Klartext), nach Zeitfreigabe die Seite geholt
  (HTTP 200, `Example Domain`), Protokoll mit allen vier Entscheidungen.
  **Nicht belegt:** der Weg über den Agenten-Chat — ein `op: chat` mit
  `web_abruf` *und* mit dem alten `list_dir` endet am Gerät mit „Ollama
  lieferte eine leere Antwort“; das trifft jedes Werkzeug, ist also nicht
  dieser Bauteil (ROADMAP, Phase 6).
- **Freigabe je Werkzeug auf Zeit** (DESIGN, Regel „Freigabe je Werkzeug auf
  Zeit“; entschieden 12.11.): `config/freigaben.json` hält je Werkzeug
  (`web_suche`, `web_abruf`, `ssh`, `run_command`) einen Modus
  `positivliste` (Vorgabe) oder `offen` mit Zeitpunkt `bis` (`null` = für
  immer), dazu `positiv` und `negativ`. **`negativ` gilt immer**, auch im
  offenen Modus und auch bei „für immer“; ein eingetragenes positives Ziel
  gilt auch nach Ablauf. Der **Ablauf wird beim Prüfen** ausgewertet
  (`freigaben::pruefen`), nicht von einem Timer — ein Neustart verlängert
  nichts. Die Werkzeugliste ist **geschlossen** (unbekannter Name →
  `werkzeug_unbekannt`); eine Dauer in der Vergangenheit wird abgelehnt statt
  still zu gelten; ein Teil-Auftrag (nur `modus`/`bis`) **behält** die
  gepflegten Listen, `[]` leert sie ausdrücklich. Jede Entscheidung wird
  protokolliert (`state/log/freigabe.log`, auch das Ja; Rotation bei 512 kB).
  Türen: Op `freigabe_lesen`/`freigabe_setzen`/`freigabe_pruefen`, Web-Modul
  `freigaben` (Dauer 15 min … 7 Tage/immer, „sofort beenden“, Listen) und
  Telegram `/frei [werkzeug 30m|2h|3d|immer|aus]`; der Agent kann **keine**
  Freigabe anlegen. Tests: 10 in `freigaben` (Vorgabe, Ablauf, für immer,
  Negativliste, Positivliste nach Ablauf, Vergangenheit, falscher Modus,
  Teilauftrag, Protokoll), 3 in `web::tests` (Rechte, Setzen+Prüfen,
  Modulliste), 3 in `telegram` (Erkennung, Dauer, Text); Gegenprobe
  `rust/gegenprobe-freigaben.sh`: 7 Verfälschungen, alle rot.
- **`/suche` in Telegram** (DESIGN 5k): der Befehl schickt zuerst „ich suche
  im eigenen Netz nach Ollama-Servern", führt dann `netzsuche::durchgang` aus
  und antwortet mit den Funden, den **neu eingetragenen** Anbietern und der
  Zahl der aufgefrischten Kataloge. Drei Fälle werden unterschieden und
  benannt: gefunden, „nichts gefunden", „Suche ging nicht" (mit Grund, z. B.
  kein angeschlossenes Subnetz). `/suche` ist ein Befehl der Tür und geht
  **nicht** in die Sitzung; „suche im netz nach …" bleibt ein Auftrag.
  Formatierung in `telegram::suche_text` (rein, kein Netz); 2 Tests, und die
  Gegenprobe `rust/gegenprobe-telegram.sh` hat jetzt 14 Verfälschungen
  (Befehl landet in der Sitzung, Grund verschluckt, „leer" als Fund) — alle
  rot.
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
- **Native Werkzeugaufrufe, Stufe 1 und 2** (DESIGN, Regel „Aufrufe, nicht
  Text“; smilez 12.11.): Das Gateway trägt `tools` in der Form von Ollama
  durch (`{"type":"function","function":{…}}`), setzt `stream` immer
  ausdrücklich (Ollama hat sonst default **true**) und gibt Aufrufe als
  `werkzeuge: [{name, argumente, id?}]` zurück. `content: ""` ist dabei kein
  Fehler mehr — „leer“ ist nur, wenn **weder** Text **noch** Aufruf kommt.
  Werkzeugbeschreibungen gelten intern **neutral** (`name`, `description`,
  `parameters`); der Serialisierer macht daraus die Ollama-/OpenAI-Form
  (`{"type":"function",…}`). Argumente werden als Objekt **oder** JSON-String
  angenommen und intern als Objekt gehalten (Ollama schickt Objekte, die
  OpenAI-Form Strings). Je Runde werden höchstens **3** Aufrufe ausgeführt
  (`MAX_WERKZEUGE_JE_RUNDE`), in der Reihenfolge ihres `index`.
  Der Agent schickt seine Schemas mit; kommt ein Aufruf zurück, läuft er über
  `tools.call()` — also durch `chimera-sohelper`, kein zweiter Weg. Das
  Text-Protokoll `TOOL: …` bleibt Rückfall für Modelle, die keine Aufrufe
  liefern. Tests: 3 in `ollama` (Form, leerer Text, Reihenfolge nach `index`),
  12 in `test_agent` (Verlauf mit `role:"tool"`, unbekanntes Werkzeug, ohne
  Ausführer nichts getan).
- **`/model` in Telegram** (`telegram.rs`): `/model` zeigt die Modellliste des
  Servers, markiert die geltende Wahl und benennt Modelle, die gemessen keine
  Werkzeuge können; `/model 3` oder `/model <name>` zieht den Verweis
  `ollama/<modell>` in `wahl.json` nach vorn (ohne Doppelung, der Rest der
  Datei bleibt). Geschrieben über `op: wahl_setzen` — die Tür schreibt nicht
  selbst an der Datei vorbei. 3 Tests (Befehle mit Botnamen, Liste mit
  Markierung und Hinweis, Reihenfolge ohne Verlust).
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
- **Gleichheit gegen die Python-Seite belegt** (`tests/test_sohelper_gleichheit.py`):
  dieselben Befehle und Pfade gehen durch `safety.py` **und** durch einen
  laufenden `chimera-sohelper`; verglichen wird das Urteil und der Text der
  Ablehnung. 45 Fälle, darunter Anführungszeichen, Backslash, leere
  Argumente, Symlink-Flucht und die Zerlegung (Ausgabe von `printf`
  gegen `shlex.split`). **Dabei vier Unterschiede gefunden und behoben:**
  die Rust-Seite zitierte mit `"` statt `'` (wie Pythons `repr`), sagte
  „nicht erlaubt" statt „nicht freigegeben", und bei kaputten
  Anführungszeichen stand eine deutsche Übersetzung statt der Meldung von
  `shlex` („No closing quotation"). Die Texte sind jetzt gleich — das
  Modell soll keinen Unterschied sehen. Gegenprobe
  (`tests/gegenprobe_sohelper_gleichheit.py`): vier Verfälschungen, jede
  wird rot (`sudo` wieder erlaubt, Netzprogramme durch, Backslash schützt
  nicht mehr, anderer Text).
- **Der Ausführer ist eingerichtet** (Schritt 1b, entschieden 10./11.11.):
  Systemnutzer `chimera-sohelper` (kein Home, keine Anmeldung, keine Gruppe
  außer der eigenen), Arbeitsordner `/opt/chimera/sohelper` (700, Eigentum
  des Ausführers — nach dem Setzen geprüft, nicht angenommen),
  Socket-Aktivierung über `/run/chimera/sohelper.sock` (Gruppe `chimera`,
  0660: nur der Agent darf fragen), Dienst mit `IPAddressDeny=any` und
  `InaccessiblePaths=/opt/chimera/config` (das venv ja, die Schlüssel
  nein). Nachweis über einen echten `--ping` und `NRestarts=0`. Neues Modul
  `99-sohelper` mit Rückbau (`99-remove-sohelper`); 59 Tests, 8 Mutationen
  in der Gegenprobe (offener Socket, falsche Gruppe, fehlende Netzsperre,
  sichtbare Schlüssel, offener Arbeitsordner, ausgefallener Nachweis,
  Zusatzgruppen).
- **Socket-Anbindung einmal statt zweimal** (`gemein::socket`): `von_systemd`
  (Socket-Aktivierung, Handle 3), `binden` (mit Prüfung „wird schon
  bedient?" und 0660) und `oeffnen`. Gateway und Ausführer nehmen dieselbe
  Funktion; `chimera-tor` bindet sein Verhalten unverändert.
- **Das Binary des Ausführers liegt im Repo** (`sohelper/chimera-sohelper-aarch64`,
  entschieden 11.11.): derselbe Weg wie beim Gateway — Prüfsumme und Stand
  daneben, aus dem Startbaum eingespielt, nie auf dem Gerät gebaut. Der
  Ausführer nennt seine Version jetzt als `chimera-sohelper <VERSION>`
  (`--version`, wie `chimera-tor`); daran prüft die Ablage, ob Binary und
  Repo zusammenpassen. Die CI baut beide Programme in einem Lauf und legt
  beide als Artefakt ab. Abgelegt wird mit **einem** Werkzeug,
  `tools/binary-ablegen.sh <binary> --art tor|sohelper`;
  `tools/gateway-binary.sh` bleibt als Kurzform für das Gateway, damit
  Skripte, Doku und Tests weiter stimmen.
- **Ausführer `chimera-sohelper` (`rust/crates/sohelper`)** — der eigene
  Prozess aus der Regel „Wer prüft, führt aus": Er nimmt Werkzeugwünsche
  über einen Unix-Socket an (eine JSON-Zeile hin, eine zurück), prüft sie
  und führt sie aus. Die Regeln sind aus `agent/safety.py` portiert, nicht
  neu erfunden: Sperrliste (`sudo`, `su`, `doas`, `pkexec`), Interpreter,
  Shell-Zeichen, gefährliche Muster, Ersetzung und Mehrzeiligkeit,
  Pfadschutz mit Symlink-Auflösung, Ausgabe kürzen. **Kein Netz:** `curl`,
  `wget`, `git` und Verwandte werden immer abgelehnt. Zerlegt wird wie
  `shlex.split(posix=True)`. Die Antworttexte sind dieselben wie in
  `tools.py`. 10 Regeltests, clippy sauber, Rauchtest über den Socket
  (Schreiben, Lesen, Auflisten, gesperrter Befehl, Pfadflucht). Noch nicht
  eingebunden: Nutzer, Ordner, Unit, Gleichheitstest gegen Python.
- **Das Gateway-Binary liegt im Repo:** `gateway/chimera-tor-aarch64`
  (2,0 MB, aarch64-musl, gebaut von der CI für `fa7edfb`) mit
  `chimera-tor-aarch64.sha256` und `chimera-tor-aarch64.stand`
  (`<commit> <hash des rust/-Baums> <version>`). Damit bringt ein Zip von
  GitHub das Binary mit: Wer das Repo als Zip holt, auf dem Pi entpackt und
  daraus installiert, braucht für das Gateway kein Netz.
- **`tools/gateway-binary.sh`:** legt ein gebautes Binary ab und schreibt
  Prüfsumme und Stand dazu; prüft vorher, dass es läuft und die `VERSION`
  der Quelle nennt (`--ohne-probe` für fremde Architekturen, mit Warnung).
- **`rust_baum_hash` und `rust_stand_schreiben` liegen in
  `installer/lib/source.sh`** statt in Schritt 55 — das Ablege-Werkzeug
  braucht dieselben Funktionen; zwei Fassungen würden auseinanderlaufen.
- **`chimera-installer.sh` in der Repo-Wurzel — der Einstieg für den
  Nutzer** (smilez, 10.11.; Vorbild `setup.sh` in rag4ll und `install.sh`
  in llmcf). `sudo sh chimera-installer.sh` aus dem Klon oder dem
  entpackten Zip; die Datei reicht an `installer/chimera-install` weiter,
  mit denselben Optionen und demselben Exitcode. Fehlt der innere
  Installer, bricht sie benannt ab. Der Hinweis „mit sudo neu starten“
  nennt jetzt die Datei, die aufgerufen wurde. Tests:
  `installer/tests/test-einstieg.sh` (16 Prüfungen, Vergleich mit dem
  inneren Installer statt eines nachgebauten Sollwerts) und
  `counter-check-einstieg.sh` (fünf Mutationen, jede rot am erwarteten
  Punkt). Portabilitätstest und Syntaxlauf der CI erfassen die Datei.
- **Blaupause: Regel „Wer prüft, führt aus“ — Werkzeuge laufen in einem
  eigenen Prozess, den der Agent nicht ändern kann.** Vorgabe smilez
  (10.11.): eine unabhängige Kontrollinstanz vor der Werkzeugausführung,
  ausdrücklich nicht als zweites Sprachmodell. Heute prüft und startet
  derselbe Prozess (`agent/tools.py`); künftig liegen Prüfung und Ausführung
  zusammen in einem eigenen Rust-Prozess mit Socket und ohne Netz, nicht im
  Gateway. Er läuft unter einem eigenen Systemnutzer `chimera-sohelper`
  (secops helper), dem der Arbeitsordner gehört. Nur Design und Roadmap
  (Phase 6) — gebaut ist noch nichts; offen ist das Pfadschema.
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
- **Blaupause: Regel „Warte-Schleife" — kein Download bricht bei einem
  Netzaussetzer ab.** Jeder Abruf läuft in einer Schleife, die den Ausfall
  meldet, pausiert und weitermacht, sobald das Netz zurück ist (`network_wait`
  für einen Host, `netz_warten_erreichbar` für Werkzeuge, die selbst laden).
  Grenze `CHIMERA_NETWORK_LIMIT` (600 s), danach ein benannter Befund statt
  eines stillen Abbruchs. Geprobt wird über TCP, nicht über ICMP.

- **Changelog-Wächter** (`tests/test_changelog.py`): prüft Abschnittsnamen,
  dass jeder nur einmal vorkommt, die Reihenfolge nach Keep a Changelog,
  keinen `Unreleased`-Block und keine Punkte ohne Abschnittsüberschrift.
  Gegenprobe im Test selbst (sechs Fälle, dazu der alte Stand als Beleg).
- **Mojo:** Neuer Bereich `netz` — TCP-Probe auf öffentliche Adressen; fehlt das Netz, startet Mojo das WLAN neu (`nmcli`/`wpa_cli`/`wpa_supplicant`/`ifup`). Gezielt abfragbar mit `--mojo --bereich netz`.
- **Installer:** Bei HTTP 404 prüft der Abruf erst die Verbindung, wiederholt, und lässt bei Netzausfall Mojo das WLAN neu starten; nach drei Runden ist es ein benannter Befund statt 91 Sekunden Stillstand.

**Anzeige**
- **Prioritäts-Verwalter** (`chimera.arbiter`): löst auf, wer das
  Ausgabegerät bespielen darf. Quellen mit fester Basis-Priorität, ein
  Platz je Quelle, Auflösung in drei Stufen (Priorität → jüngster
  Zeitstempel → feste Quellenreihenfolge). Kurze Laufzeit plus
  Erneuerungsbedingung statt langer Laufzeit, damit kein Eintrag
  hängenbleibt, den jemand zu löschen vergisst.
- **Statuszeile** (`chimera.display.statusline`) in den unteren 40 Zeilen
  des 240×280-Panels, angeschlossen in `NoisyRenderer.show()`. Sieben
  Quellen von Abschaltmeldung bis Leerlaufbeschriftung.
- Der Verwalter ist **ein Baustein für zwei Nutzer** (Statuszeile jetzt,
  LED später). Die Vorlage nimmt an dieser Stelle bewusst zwei
  Umsetzungen in Kauf; das wäre die Doppelimplementierung, die im Projekt
  schon einmal drei Varianten derselben Logik erzeugt hat.
- Der Quellenkatalog prüft beim Start seine eigenen Abstände. Ein zu eng
  einsortierter Eintrag lässt die Statuszeile **nicht starten**, statt
  später „manchmal" falsch zu sein.
**Ausdruck**
- Mood-Vokabular, Validator und Registry (`chimera.mood`). Schema für das
  Sprachmodell und Prüfung entstehen aus **einer** Tabelle.
- Freie Zeichenformen: elf Grundformen mit relativen Koordinaten, Ebene
  und Bewegung. Benannte Bausteine sind Vorschläge — ein unbekannter Name
  wird übernommen und über eigene Formen dargestellt.
- Mischen und Variieren ohne Sprachmodell; Farben über den Farbton, damit
  Rot und Blau über Violett laufen statt über Grau.
- Übergänge über alle Felder, weich und hart. `fast_track` schaltet
  sofort, damit ein Schreck nicht einblendet.
- 41 Moods aus Noisy als Startbestand, ohne die Audio-Kopplung.
**Anzeige**
- Renderer aus Noisy übernommen und auflösungsrelativ gemacht: Bildgröße
  kommt vom Panel, Ausgabe über ein beliebiges `Panel`, Zustand statt
  Orchestrator.
- Bildausgabe in den Panelspeicher über SPI. Die Umrechnung nach RGB565
  läuft über `numpy` und ist rund 25-mal schneller als bildpunktweise
  (2,5 ms gegen 62,9 ms je Bild).
**Sprachmodelle**
- Anbieter-Registry mit Aufgaben und Gruppen. Der Rückfall geht **über
  Anbietergrenzen**: Ist Ollama weg, hilft ein zweites Ollama-Modell nicht.
- Ollama mit Platzhalter-Erkennung und Netzsuche; Claude getrennt nach Abo
  und API-Schlüssel, jede Antwort trägt ihre Herkunft.
- Client-Kennung für den Abo-Weg wird zur Laufzeit ermittelt (OpenMinis
  PR #407), mit Rückfallwert wenn die CLI fehlt.
- Ersteinrichtung sucht, schlägt vor und übernimmt — jede Zeile änderbar.
**Agent**
- Werkzeugschleife mit fünf Werkzeugen: Befehl ausführen, Datei lesen und
  schreiben, Verzeichnis auflisten, Gesicht setzen.
- Sicherheitsschranke aus openclawgotchi übernommen: keine Shell, keine
  Verkettung, keine Ersetzung, keine verschachtelten Interpreter, `sudo`
  gesperrt. Ergänzt um Netzsperre und Pfadschutz gegen `..` und Symlinks.
- Vorprüfung und JSON-Reparatur: abgebrochene Argumentangaben werden
  gerettet statt verworfen.
- Schleifenerkennung, die **vor** der Ausführung greift und dem Modell
  sagt, dass es feststeckt. Wechselnde Ergebnisse gelten nicht als Kreis.
- Kontextschwellen, gestaffelt nach Fenstergröße und geprüft gegen das
  Modell, das die Anfrage **tatsächlich bedient**.
- Der Agentzustand ist am Gesicht ablesbar: denkt, arbeitet, spricht,
  verwirrt.
- Skills im `SKILL.md`-Format mit **Voraussetzungsprüfung**: Ein Skill,
  dessen Programme fehlen, wird gar nicht erst angeboten — genannt wird er
  trotzdem, mit Grund.
- Gedächtnis mit Rangordnung: dauerhafte Notizen sind für den Agenten nur
  lesbar, Tageslogs schreibt er selbst. Beim Einspeisen wird gesagt, dass
  es Hintergrund ist und nicht Auftrag.
**Installer**
- `chimera-install` mit Modulen, `--only`, `--list`, `--dry-run`, `--check`.
- Modul 10 `preflight`: erkennt Board, Betriebssystem und Bootmethode
  getrennt, liest das Whisplay-EEPROM, meldet die Bauvoraussetzungen.
- Boardprofile für Pi Zero 2 W und Radxa ZERO 3W samt Tabelle bekannter
  Kombinationen. Unbekanntes führt zum Abbruch mit Auskunft, nicht zum
  Rateversuch.
- Protokoll je Lauf, auch bei Erfolg; die jüngsten 20 bleiben erhalten.
- Atomares Schreiben mit geprüftem `mktemp`; leere Eingaben werden
  abgelehnt.
**Blaupause**
- **Regel 10p:** Was beim Laden abstürzt, wird beim nächsten Start nicht
  wieder geladen (Startmarke, Quarantäne, gemeldeter Rückfall,
  `StartLimitBurst=`).
- **Regel 10q:** Speicher wird am Prozess gemessen (`VmRSS`/`VmHWM`/
  `VmSwap`) und vom Prozess selbst begrenzt. Anlass ist ein auf zwei
  Geräten unabhängig ausgewertetes Absturzbild einer Android-App.
- **Anzeige:** Der Installer setzt vor dem Anhalten der Dienste das Gesicht `UPDATE` (bernsteinfarben, fokussierte Augen, Sternchen); das Bild bleibt bis zum Dienststart stehen.
- **Sitzung:** Neue Operation `gesicht` am Sitzungs-Socket — die Anzeige lässt sich ansprechen, ohne die Sitzung zu bedienen.
- **Anzeige:** Fortschrittsbalken während des Installer-Laufs — eine Stufe gleich viel, „Updating…" darüber; der Stand überlebt den Selbstneustart und springt nicht zurück.
- **Anzeige:** LED zeigt den Verlauf — gelb blinkend während des Updates, grün bei Abschluss, ruhig gelb bei Befund, rot SOS bei Fehler.
- **Anzeige:** Jede Backlight-Änderung wird mit Grund protokolliert; der Zeichner schreibt eine Spur (`/run/chimera-setup/zeichner.log`).
- **Installer:** Bei einem Fehler ab rc 2 startet Mojo (`--mojo --miracle`) abgekoppelt als `chimera-mojo-install`.
- **Gateway:** Rust-Grundlage `rust/` mit dem Programm `chimera-tor`; die CI baut es statisch für aarch64 und legt es mit SHA-256 als Artefakt und auf `entwicklung` als Prerelease `rust-<commit>` ab.
- **Installer:** Neues Modul 55 lädt das Gateway-Binary `chimera-tor` zum Commit der Quelle (`rust-<commit>`), prüft SHA-256 und Version und legt es nach `/opt/chimera/bin`; Rückbau 55 entfernt es.
- **Gateway:** `chimera-tor --dienst` bedient einen Unix-Socket (`ping`, `status`); `--ping` fragt ein laufendes Gateway ab.
- **Gateway:** Ollama läuft über das Gateway (`chat`, `modelle`); der Dienst nutzt es, sobald es antwortet, und zeigt „ollama @ Host“. Ohne Gateway bleibt der direkte Weg.
- **Installer:** Neues Modul 99 legt den Nutzer `chimera-tor` und die Units `chimera-tor.socket`/`.service` an (Socket-Aktivierung, `MemoryMax=10M`); Rückbau 99 entfernt sie.
- **Installer:** Modul 00 hält den Commit der Quelle in `state/quelle-commit` fest.
- **Sitzung:** Alle Eingaben und Antworten laufen als nummerierter Ereignisstrom; der Dienst bedient dafür den Socket `/run/chimera/sitzung.sock` (`anmelden`, `frage`, `status`, `ping`). Mit Bezugsnummer `ref` und Umleitung fremder Sitzungs-Kennungen auf die Hauptsitzung.
- **Installer:** Modul 99 legt zusätzlich `chimera-sitzung.socket` an (Besitzer `chimera`, Gruppe `chimera-tor`, Modus 0660); Rückbau 99 entfernt es.
- **Installer:** `ca-certificates` ist zwingend; der Nachweis prüft, dass das Zertifikatsbündel vorhanden und nicht leer ist (Modul 20).
- **Installer:** Der Preflight (Modul 10) meldet eine unplausible Uhr als Befund, weil TLS Zertifikate gegen die Zeit prüft.
- **Sitzung:** Der Verlauf liegt auf der Platte (`sitzungen-ablage/<id>/verlauf.jsonl`) und übersteht Neustarts; Verdichten lässt das Protokoll unberührt.
- **Sitzung:** Wechsel der Hauptsitzung mit Übergabe (`wechseln`): `haupt` zeigt auf die neue Sitzung, die alte ist nur lesbar, die vorletzte wird archiviert, Archive über 3 Tage werden gelöscht. Neue Operationen `wechseln`, `sitzungen`, `lesen` am Sitzungs-Socket.
- **Gateway:** Web-Oberfläche als Plattform aus Modulen (`module/*/manifest.json`, eingebaut oder unter `/opt/chimera/web/module/`), Anmeldung mit Passwort, Chat-Modul am Strom der Hauptsitzung. Ohne `CHIMERA_WEB_PASSWORT_HASH` bleibt sie zu.
- **Gateway:** `chimera-tor --passwort-hash` erzeugt den Passwort-Hash aus der Standardeingabe.
- **Installer:** Modul 99 trägt das Web-Passwort ein: `CHIMERA_WEB_PASSWORT` im Lauf wird über stdin gehasht und nur der Hash landet in der `.env`; ein vorhandener Hash bleibt, das Gateway startet danach neu.
- **Installer:** `CHIMERA_RUST_LOKAL=<Pfad>` legt ein selbst gebautes `chimera-tor` ab (ohne CI, ohne Commit); Versions- und Laufprobe gelten unverändert.
- **Gateway:** Die Web-Oberfläche bedient nur Anfragen aus dem eigenen Netz (Loopback, private, Link-Local, IPv6-ULA); alles andere bekommt 403. `CHIMERA_WEB_LAN_NUR=0` schaltet das ab.
- **Gateway:** Web-Modul „Status“ zeigt CPU-Auslastung in % (gesamt und je Kern), Takt in MHz, Temperatur, Last, Arbeitsspeicher und Platte in MB/GB und %, Laufzeit und den Zustand der Chimera-Dienste, je mit Balken und Warnstufe; ein nicht lesbarer Wert erscheint als „nicht lesbar“, nie als 0.
- **Gateway:** `chimera-tor --module-neu NAME --titel-de …` legt ein Web-Modul aus der Vorlage an (Manifest und JavaScript, nur Variablen auszufüllen) und prüft es mit demselben Code wie das Laden; `--module-pruefen VERZ` prüft ein vorhandenes Modul und nennt seine SHA-256-Prüfsumme; `--module-vorlage` gibt die Variablen aus.
- **Gateway:** Ein Web-Modul darf nur Rechte aus einer festen Liste verlangen; ein unbekanntes Recht verwirft das Modul mit Meldung.
- **Gateway:** Neue Status-Messungen sind Sonden (`impl Sonde` plus eine Zeile in `sonden()`); die Oberfläche zeigt nur die gelieferten Zeilen.
- **Installer:** Modul 99 hält den laufenden Dienst kurz an, wenn es den Sitzungs-Socket erstmals einschaltet (systemd verweigert sonst den Start), und prüft den Zustand der Sockets statt nur das Manifest.
- **Gateway:** Datenschicht für Anbieter, Schlüssel, Katalog und Wahl (`config/anbieter`, `config/geheim`, `state/katalog`, `config/wahl`): atomares Schreiben, kaputte Dateien und Verweise ins Leere werden gemeldet und bleiben liegen, Schlüssel erscheinen in keiner Antwort. Neue Operationen am Gateway-Socket: `anbieter_liste`, `anbieter_setzen`, `anbieter_entfernen`, `schluessel_setzen`, `wahl_lesen`, `wahl_setzen`.
- **Installer:** Modul 99 legt die vier Ablagen an (Modus 700, Besitzer `chimera-tor`) und beschränkt das Schreiben der Gateway-Unit darauf (`ReadWritePaths`); `state/` ist danach 710 `root:chimera-tor`.
- **Gateway:** Netzsuche: Das Gateway sucht im eigenen Subnetz (bis /22) nach Ollama-Servern, trägt jeden Fund als Anbieter ein und füllt dessen Katalog; ein vom Nutzer entfernter Server bleibt entfernt. Aus mit `CHIMERA_NETZSUCHE=0`, Abstand mit `CHIMERA_NETZSUCHE_S` (Vorgabe 300 s).
- **Gateway:** Katalog eines Ollama-Servers mit Größe, Kontext und gemessener Werkzeugfähigkeit (`/api/show`); nicht Messbares erscheint als „unbekannt“. Neue Operationen am Socket: `katalog_aktualisieren`, `netzsuche`.
- **Web-Oberfläche:** Neues Modul „Ollama“: Server hinzufügen, entfernen, ein- und ausschalten, Modelle holen, ein Modell testen. Neue Rechte `anbieter-lesen` und `anbieter-schreiben`; nur eingebaute Module dürfen sie nutzen.
- **Anzeige:** Neuer Ausdruck `SPEAK` für den Zustand „spricht“: Blick geradeaus, kein Zubehör, Mund mit vier Phasen (zu, halb, offen, halb) im Kreis, jede Phase mehrere Bilder lang (`SPEAK_HALTE`, Vorgabe 3). Neuer Mundstil `speak` im Schema.
- **Anzeige:** Nach jeder Antwort meldet die Agentenschleife und die Telegram-Tür `wartet`, auch nach einem Fehler; das Gesicht bleibt nicht auf dem letzten Ausdruck stehen.
- **Tests:** `tests/test_gesicht_zustand.py` prüft die Zuordnung Zustand zu Ausdruck gegen die echte Bibliothek, die Mundphasen im echten Renderer und das `wartet` nach jeder Antwort; `tests/gegenprobe_gesicht.py` verfälscht dazu zwölf Stellen.
- **Tests:** `tests/test_regelnamen.py` verhindert neue nummerierte Regeln in `docs/DESIGN.md`; die bestehenden Nummern stehen als Altbestand-Liste, die nur kürzer werden kann. `tests/gegenprobe_regelnamen.py` prüft das.
- **Tests:** `rust/gegenprobe-daten.sh`, `rust/gegenprobe-anbieter.sh` und `rust/gegenprobe-netzsuche.sh` verfälschen je Stelle die Datenschicht, die Anbieter-Schnittstelle und die Netzsuche; `tests/test_cli_doku.py` prüft, dass jede Gegenprobe in `docs/CLI.md` steht.
- **Dokumentation:** `docs/research/ACP.md` klärt die drei Protokolle mit dem Kürzel ACP und liest den Agent Client Protocol samt Android Studio Rabbit 2; `docs/research/ACP-MCP.md` vergleicht ihn mit MCP; die Regel „ACP“ legt Chimera als Agent hinter einer eigenen Tür fest. Die Regel „MQTT“ legt einen Broker in Rust fest, der gespeicherte Moods auf dem Display auslöst; PaKaChi-SM ist das Vorbild.
- **Dokumentation:** `docs/research/MOJO.md` hält fest, was Mojo (Gesundheitsprüfung mit Reparaturstufen) ist, was für Chimera taugt und was am Gerät gemessen wurde; die Regel „Mojo“ in `docs/DESIGN.md` beschreibt den Bau.
- **Dokumentation:** `docs/CLI.md` listet alle Befehle, Optionen und Umgebungsvariablen nach Kategorie, zweisprachig; `tests/test_cli_doku.py` prüft sie in beide Richtungen gegen die Programme.
- **Anzeige:** Eigenes Treiberpaket `chimera.displays` — Whisplay-LCD, LED,
  Backlight und Taste laufen ohne Herstellercode; ein neues Panel ist ein
  Ordner mit `display.json` und `panel.py`.
- **Anzeige:** Erkennung ohne Treiber (`python3 -m chimera.displays
  erkennen`): Panel-Kennung per SPI, Codec per I2C; Spuren früherer
  Einrichtung wählen nicht mehr.
- **Ton:** Overlays werden zur Laufzeit geladen (`python3 -m chimera.displays
  ton whisplay`); die Bootkonfiguration bleibt neutral, damit dieselbe
  Karte auch in GamePi13 und E-Paper-Geräten startet.
- **Installer:** Python-Abhängigkeiten werden mit Versionsprüfung
  hergestellt — Fehlendes oder Veraltetes wird geholt, Vorhandenes nicht
  angefasst; numpy gehört jetzt dazu.
- **Anzeige:** Die RGB-LED zeigt den Zustand (hört zu, denkt, spricht,
  Warnungen) und sonst gedimmt die Farbe des Gesichts; die Seitentaste
  quittiert per LED.
- **Installer:** Modul 46 misst die Mikrofone der Anzeige und wählt die
  brauchbaren (beide, links, rechts); Spracheingabe nimmt über das Gerät
  `chimera_mikro` auf.
- **Boot:** `chimera-hardware.service` erkennt bei jedem Start die Anzeige,
  lädt den Ton und übergibt beides an den Dienst — nach einem Kartentausch
  startet das Gerät ohne Installerlauf richtig (`chimera-install --hardware`).
- **Protokolle:** Der Dienst schreibt sein Protokoll als Datei und bringt es beim
  Stoppen und in Ruhezeiten (spätestens stündlich) auf die Speicherkarte.
- **Speicher:** Der Installer richtet zram (75 % des Arbeitsspeichers) und
  eine nach Kartengröße gestaffelte Auslagerungsdatei ein (2/4/8/16 GiB);
  der Rückbau stellt den früheren Zustand wieder her.
- **Dienst:** Chimera läuft als systemd-Dienst `chimera.service` unter
  eigenem Systemnutzer `chimera`, startet nach einer Aktualisierung neu
  und begrenzt Neustarts bei wiederholtem Absturz.
- **Dienst:** `python -m chimera --dienst` läuft ohne Terminal bis zum
  Stoppsignal; Telegram startet mit, wenn ein Token eingetragen ist.
- **Rückbau:** `chimera-uninstall` entfernt Dienst und Dienstnutzer; ein
  schon vorhandener Nutzer und die Nutzerdaten bleiben.
- **Rueckbau:** Die Python-Umgebung (venv samt Verdrahtung) laesst sich
  mit Rueckbauen — `chimera-uninstall` fuert den Schritt 50 jetzt mit.
- **Konfiguration:** Die Umgebungsvorlage `.env.example` wird als
  `/etc/chimera/.env` abgelegt (600, nur Platzhalter) — ohne eine von
  Hand ausgefuellte Datei zu ueberschreiben. Was fehlt, nennt
  `--pruefen`.
- **Installer:** Ein Modul kann "eingerichtet, Neustart noetig" (rc 3)
  melden, ohne den Lauf abzubrechen. Der Neustartwunsch wird EINMAL am
  Ende gemeldet, der Gesamt-Exitcode bleibt 3.
- **Installer:** Der Whisplay-Herstellerinstaller wird auf einen Commit
  festgelegt und vor dem Aufruf gegen eine Pruefsumme geprueft. Ein
  geaenderter Fremdstand bricht BENANNT ab, statt als root ausgefuehrt zu
  werden.
- **Installer:** Der Whisplay-HAT wird auch ohne programmiertes EEPROM
  erkannt — ueber den `dtoverlay`-Eintrag, die ALSA-Karte und das gebaute
  Kernelmodul. Welche Quelle gegriffen hat, wird benannt.
- **Installer:** Kernelmodule werden per `modprobe` geprueft, nicht mehr
  nur per Dateiexistenz — ein ABI-inkompatibles Modul meldet keinen
  Erfolg mehr.
**Werkzeug**
- **GitHub Actions** (`.github/workflows/tests.yml`): Python-Tests auf 3.11
  und 3.13, Installer-Tests unter **dash und BusyBox** (beide unterscheiden
  sich von bash, aber nicht gleich), Syntaxprüfung aller Skripte, dazu ein
  Trockenlauf gegen ein erfundenes Wurzelverzeichnis — der prüft, dass der
  Installer im Trockenlauf wirklich nichts anfasst, auch keine Sicherung.
**Installer: Abhängigkeiten, Bestand, Anzeigen**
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
- **Modul 40 (`40-anzeige.sh`) richtet die Anzeige ein**, über eine
  Registry (`lib/anzeigen.sh`) statt über Fallunterscheidungen: `whisplay`,
  `st7789`, `epaper`, `keine`. Eine neue Anzeige ist ein Eintrag. Der
  Herstellertreiber wird aufgerufen, nicht nachgebaut — aber mit
  gesicherter Bootkonfiguration, eigenem Protokoll und Prüfung am
  Ergebnis. Exitcode 3 heißt „Neustart nötig", also weder Erfolg noch
  Fehlschlag. Nimmt den Nutzer außerdem in die Gruppen `audio`, `spi`,
  `gpio` und `i2c` auf — ohne sie meldet `aplay -l` „keine Soundkarten",
  obwohl die Karte läuft.
- **Netzzugriffe überleben Unterbrechungen (`lib/netz.sh`).** Ein Ausfall
  ist eine Pause, kein Ende: Downloads setzen fort (`curl -C -`), zwischen
  den Versuchen wird auf das Netz gewartet, und **jeder** Abbruch wird
  gemeldet. Ein stiller Wiederholungsversuch sieht von außen aus wie ein
  Hänger. Erreichbarkeit wird über TCP geprüft, nicht über ICMP; fehlt das
  Werkzeug dafür, heißt das „nicht prüfbar", nicht „nicht erreichbar".
**Bedienschnittstelle (H4)**
- **Sitzung und Kanal** (`chimera.agent.session`). Der Kern von Regel 5d:
  ein Agent, ein Verlauf, beliebig viele Türen. Eine Sperre serialisiert
  den Zugriff — der Agent ist nicht wiedereintrittsfähig, zwei
  gleichzeitige Läufe würden sich den Verlauf überschreiben. Ein Kanal
  beschreibt nur Ein- und Ausgabe und hält keinen eigenen Zustand
  (Regel 5i).
- **Telegram** (`chimera.bot.telegram`), ohne Fremdbibliothek — die
  Bot-API ist HTTPS mit JSON, das kann die Standardbibliothek. Auf 512 MB
  ist jede vermiedene Abhängigkeit eine gesparte. Positivliste erlaubter
  Absender ist Pflicht (Regel 5j): Ohne Liste startet der Bot nicht.
- **Der Zusammenbau** (`chimera.app`, `python3 -m chimera`). Den gab es
  vorher nicht — der Agent wurde nirgends instanziiert. Setzt nichts
  voraus: ohne Anbieter, ohne Panel, ohne Skills läuft es und sagt, was
  fehlt.
**Anzeige**
- **Der Renderer wird jetzt angeschlossen und gestartet.** Vorher setzte
  das Gesicht Ausdrücke auf einen Zustand, den niemand las — ein offenes
  Ende nach Regel 10h. `start_display()`/`stop_display()` führen ihn als
  Faden; das Panel wird durchgereicht statt weggeworfen (Regel 7b).
- **Die Bildrate gehört zum Panel** (Regel 7a). Ein LCD will 15 Bilder je
  Sekunde, E-Ink eines alle paar Sekunden; bei `fps = 0` zeichnet der
  Renderer nur auf Anstoß. Damit trägt derselbe Renderer beide
  Anzeigearten, ohne Sonderweg — ein neues Panel setzt eine Zahl.
- `tools/check-globals.py` — findet Namen, die eine Funktion als global
  liest, die es aber nicht gibt. Statisch, ohne Ausführung.

- **Mojo macht nach einem Neustart weiter.** `chimera-mojo-fortsetzung.service`
  läuft einmal nach dem Start — nur wenn der Marker `state/mojo-fortsetzen.json`
  steht (`ConditionPathExists`, kein Zeitgeber), geordnet **nach** den Diensten,
  und ruft `chimera-tor --mojo --miracle --fortsetzen`. Im Manifest, im
  Rückbau abgedeckt, Nachweis über `is-enabled` (die Unit ist absichtlich meist
  inaktiv). Test `test-mojo.sh` 81 ok, sieben neue Mutationen in
  `counter-check-mojo.sh`.
- **LED meldet jeden Ausgang des Installer-Laufs.** Bisher gab es ein
  Abschlusszeichen nur, wenn der Lauf die Dienste angehalten hatte — ein Lauf
  ohne Änderung („alles aktuell") zeigte gar nichts. Jetzt: `ok` grün fest,
  `nichts` grün langsam blinkend, `befund` gelb fest, `neustart` blau blinkend,
  `fehler` rot SOS. Liegt der Dienst still auf den Leitungen, meldet der
  Installer über den Sitzungs-Socket (neue Operation `led`), der Renderer setzt
  die Farbe (neue LED-Quelle `installer`, Muster `sos`).
- **Ruhe-Bildrate** (`NoisyRenderer.RUHE_FPS`, Vorgabe 2 Bilder/s; `0` heißt
  „nicht zeichnen"): Der Zustand bestimmt die Bildrate. Volle Rate nur bei
  Blinzeln, Sprechen/Reden, Partikeln, Takt/gehörtem Pegel, Bewegungsphysik
  und nach einem Zustandswechsel (`wecken(sekunden)`); sonst zeichnet die
  Schleife mit der Ruhe-Rate. Am Pi gemessen: 35,5 % → 10,8 % eines Kerns,
  577 → 134 `write()`/s, 383 → 86 KB/s. Test `test_bildrate.py` 25 ok,
  Gegenprobe `gegenprobe_bildrate.py` 8 ok (sieben Mutationen).
- **Taste ohne Abfrage im Takt:** `Leitungen.request(kanten=…)` fordert
  Kantenereignisse an (`event_buffer_size`, `GPIO_V2_LINE_FLAG_EDGE_RISING/
  FALLING`), `ereignisse()` wartet im Kern auf die Flanke. Die Tastenschleife
  fragte vorher alle 5 ms ab (200 `ioctl`s je Sekunde, ~1,3 % eines Kerns);
  ohne Kanten greift die Abfrage als Rückfall. Fremde Ereignisse werden
  aufgehoben, nicht verworfen. Test `test_gpio_kanten.py` 23 ok, Gegenprobe
  8 ok. Am Pi: Gesamtlast 10,8 % → 9,5 %, Protokoll „Taste:
  Kantenereignisse“.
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
- **Installer: die Arbeit läuft abgekoppelt** (`chimera-installhelper`, eine
  transiente `oneshot`-Unit). `chimera-install` startet sie und kehrt zurück;
  ohne root wird der Aufruf abgelehnt, statt in der SSH-Sitzung zu laufen, und
  ein zweiter Aufruf hängt sich an den laufenden Lauf, statt einen zweiten zu
  beginnen.
- **Installer: die Klammer um den Lauf** — Dienste anhalten, Dateien tauschen,
  in der gemessenen Reihenfolge starten (Sockets **vor** Diensten), danach der
  Nachweis, dass alles läuft. Das Gateway wird dabei über seinen Socket
  **geweckt** und nicht direkt gestartet: Ein direkter Start scheitert am Pi,
  weil `LISTEN_FDS` fehlt.
- **Installer: SSH-Schutz** gegen den OOM-Killer — Drop-in
  `ssh.service.d/10-chimera-oom.conf` mit `OOMScoreAdjust=-900`. Anlass:
  Sitzungsprozesse standen auf `oom_score_adj=0` und waren die ersten Opfer,
  wenn die Speichergrenze griff.
- **Anzeige: Komponenten-Pipeline, Blink-Engine, Nachlauf-Effekte und
  Software-Dimming** kamen mit dem Renderer aus Noisy und laufen auf Zuständen
  statt auf einem Orchestrator; Muster sind reine Funktionen der Zeit
  (Regel 7d).
- **Ausdruck: Herkunft, Anlage- und Nutzungszeit** stehen an jedem
  Bibliothekseintrag; Einträge, die nur für einen Anlass gebaut wurden, werden
  nach dem Gebrauch wieder aufgeräumt.
- **Werkzeug:** `tools/contact-sheet.py` legt alle Ausdrücke als
  Kontaktbogen auf ein Blatt — Muster auf einen Blick statt eine Datei je
  Mood.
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

### Geändert
- **Der Status-Reiter zeigt nur noch, was man auch bedienen kann** (smilez,
  30.11.2026, am Gerät gesehen). Vier Punkte:
  1. **Die Socket-Zeilen sind weg.** `chimera-tor.socket` und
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
  Beleg: `cargo test chimera-tor` **590 ok**, zwei neue Fälle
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
  (`tailscale set --operator=chimera-tor`, Entscheidung smilez) — damit darf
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
  `/run/chimera/tor.sock`; erst ein „erlaubt" führt aus. Ziel ist der
  **Programmname** (Basename von `argv[0]`, klein), nicht die ganze Zeile.
  **Keine Antwort heißt nicht erlaubt:** ist das Gateway nicht erreichbar,
  läuft nichts, und der Text sagt beides („'ls' ist nicht freigegeben: das
  Gateway ist nicht erreichbar …"). Die harten Regeln (`sudo`, Interpreter,
  Shell-Zeichen, Netzprogramme) bleiben unabhängig — `offen` erlaubt mehr
  Ziele, nicht mehr Programme. Damit `run_command`/`ssh` weiterhin nutzbar
  sind, öffnet der Nutzer sie befristet über `/frei` bzw. das Modul
  `freigaben`; **ohne Freigabe ist der Befehlsstart zu** (das ist die
  Folge der Entscheidung, nicht ein Nebeneffekt). Die Unit bekommt dafür
  `SupplementaryGroups=chimera` (der Socket gehört `chimera-tor:chimera`,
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
- **Modul 55 legt beide Rust-Binaries ab** (`chimera-tor` **und**
  `chimera-sohelper`); die Prüfung (Prüfsumme, Architektur, Laufprobe,
  fremde Datei, Manifest) steht in `installer/lib/binary.sh` und wird von
  Schritt 99-sohelper mitbenutzt. Fehlt eines der beiden, ist das ein
  Befund (rc 1); das andere wird trotzdem abgelegt.
- **Gateway-Binary neu gebaut und abgelegt** (nach 2.3a): `gateway/chimera-tor-aarch64`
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
  Gateway (`root:chimera-tor` 0640), der Dienst liest `config/dienst.env`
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
  Die `.env` gehört jetzt `root:chimera-tor` — gesetzt in Schritt 99, weil
  der Nutzer erst dort entsteht (in Schritt 98 wäre der `chown` ein stiller
  Fehlschlag). `provider/setup.py` hat keinen Rückfall mehr auf den
  direkten Weg: Ohne Gateway ist Ollama „nicht verfügbar", und das
  Protokoll sagt warum. **Am chimera-pi belegt:** `IPAddressDeny=::/0
  0.0.0.0/0`, Unit laedt nur `dienst.env` und `anzeige.env`, `.env` gehoert
  `root:chimera-tor`, keine Schluesselnamen mehr in der Umgebung des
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
  lag unter `state/` — `root:chimera-tor`, 0710, der Dienst läuft als
  `chimera`. Ergebnis: bei jedem Takt `[Errno 13] Permission denied`, am Pi
  24 Zeilen in zehn Minuten. Jetzt liegt sie im RuntimeDirectory
  (`/run/chimera/state/lebenszeichen.json`), das dem Dienst gehört, und ein
  Fehlschlag wird **einmal** gemeldet statt alle 10 s. Ein eigenes Blatt
  musste es sein: ein `RuntimeDirectory` wird beim Stoppen gelöscht — mit
  `/run/chimera` in der Liste räumte ein Neustart `tor.sock` und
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
  Pi gefunden): `sudo chimera-tor --geheim-ssh <host>` schrieb
  `config/geheim/ssh/<host>` als `root:root 0600`; das Gateway läuft als
  `chimera-tor` und sah die Datei nicht — die Aufnahme antwortete
  „Für den Host liegt kein Passwort in der Ablage", obwohl das Ablegen
  „abgelegt" gemeldet hatte. Jetzt übernimmt die Datei den **Eigentümer ihres
  Ordners** (der gehört `chimera-tor`), nicht den des Aufrufers. Test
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
  und `chimera-tor` lief ohne Zusatzgruppen. Erster echter `op: ssh`-Aufruf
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
  `config/freigaben/freigaben.json` (700 `chimera-tor`, wie `config/wahl/`);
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
  (`chimera-tor --mojo --miracle --bereich netz`): Lag ein Ergebnis mit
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
     entsteht kein Listener (port 8080 gehört `chimera-tor`, der
     Web-Oberfläche). Ein leerer `befehl` wird mit `befehl_fehlt` abgelehnt.
  4. **Dabei gefunden:** `sudo chimera-tor --geheim-ssh` legte das Passwort
     als `root:root` ab, das Gateway sah es nicht (siehe „Behoben", `0def7e6`)
     — behoben und am Gerät nachgemessen: die Datei gehört danach
     `chimera-tor`, die Aufnahme liest sie.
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
  `chimera-tor --dienst` 1,6 MB und 0,2 % eines Kerns; Mojo-Prüfung 528 ms bei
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
