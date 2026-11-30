# Fortlaufende Prüfung (CI)

## Warum

Die Tests dieses Projekts sind eigenständige Läufer, die von Hand
gestartet werden. Das funktioniert — solange jemand daran denkt. Genau das
ist zweimal schiefgegangen: Beim `Registry.load()`-Fehler und beim
Renderer-Startbefehl waren alle Tests grün, weil niemand den einen Zweig
aufgerufen hatte.

CI nimmt das *Daran-Denken* aus der Gleichung. Und sie prüft auf einer
**anderen Shell** als die Entwicklungsumgebung: dort BusyBox `ash`, in der
Pipeline zusätzlich `dash`. Beide unterscheiden sich von `bash`, aber
nicht auf dieselbe Weise — was auf einer läuft, muss auf der anderen nicht
laufen.

## Was geprüft wird

| Job | Inhalt |
|---|---|
| `python` | Alle `tests/test_*.py` einzeln, auf Python 3.11 und 3.13. Dazu `tools/check-globals.py` über `src/`, `tests/`, `tools/`. |
| `installer` | Alle `installer/tests/test-*.sh` unter **dash** und **BusyBox**, dazu Syntaxprüfung jedes Skripts. |
| `rust` | **Eigener Workflow** (`.github/workflows/rust.yml`), läuft nur bei Änderungen an `rust/**` oder `VERSION` — siehe unten. Auf einem arm64-Runner: `cargo test`, `cargo deny` (Lizenzen nach Positivliste, RustSec), Release-Build für `aarch64-unknown-linux-musl`. Das Binary muss statisch sein, laufen und die Version aus `VERSION` nennen. Ergebnis mit SHA-256 als Artefakt `chimera-rust-aarch64-<commit>`; auf `entwicklung` zusätzlich als Prerelease `rust-<commit>` (anonym ladbar). |
| `trockenlauf` | Preflight und Modul 40 gegen ein erfundenes Wurzelverzeichnis (Regel 10d) — und die Prüfung, dass der Trockenlauf wirklich nichts anfasst. |

Die Tests werden **einzeln** aufgerufen, nicht über einen Sammelbefehl:
Ein Fehlschlag soll die übrigen nicht verdecken.

### Seit 30.11. laufen nur die betroffenen Tests

Die CI ruft nicht mehr jede Testdatei auf, sondern die, deren Abhängigkeiten
sich geändert haben — `tools/testauswahl.py` leitet die Zuordnung **aus dem
Code** ab, sie wird nicht gepflegt:

- **Importe**: `from chimera.agent.loop import X` zeigt auf
  `src/chimera/agent/loop.py`. Weil eine Testdatei indirekt hängen kann
  (Test → `loop` → `tools`), wird der Importgraph mitverfolgt.
- **Pfadangaben**: Zeichenketten wie `"installer/lib/gateway.sh"` und
  Ketten wie `HIER / "js" / "x.mjs"` (auch wenn die Kette an einer Variablen
  hängt).
- **Eine Ebene tiefer**: Ein JS-Rahmen lädt die echte `.mjs`, eine
  Shell-Gegenprobe ruft ihren Test — was dort genannt wird, zählt mit.

**Was sich nicht zuordnen lässt, läuft immer.** Lieber ein Test zu viel als
eine Zusage ohne Wächter. Bei 195 Testdateien sind das 4.

Ohne Vergleichsstand (Handstart, flacher Klon, erster Push) laufen **alle**
Tests — `workflow_dispatch` ignoriert die Auswahl bewusst.

### Die Gegenproben laufen endlich mit

Bis 30.11. liefen die 56 `tests/gegenprobe_*.py` in der CI **nie**, nur von
Hand. Deshalb blieben neun von ihnen veraltet, ohne dass es jemand merkte:
sie fanden ihren Anker nicht mehr und meldeten "Stelle nicht gefunden",
statt rot zu werden. Eine Gegenprobe, die nichts beweist und grün aussieht,
ist schlimmer als keine.

Sie laufen jetzt mit — aber nur die betroffenen. Zwölf sind rot geworden;
ihre Art und ihr Grund stehen in `tests/gegenproben-quarantaene.txt`, und
`tests/test_gegenproben_quarantaene.py` wacht darüber:

- **`geraet`** (3): brauchen SPI, I2S oder laufende Dienste — gehören auf den
  Pi, nicht in die CI.
- **`veraltet`** (9): beweisen derzeit nichts. Das ist eine Schuld, keine
  Ausnahme — sie steht als Punkt in `docs/ROADMAP.md`, und die CI gibt die
  Zahl bei jedem Lauf aus.
- Der **Deckel** steht bei 12. Wächst die Liste, muss jemand ihn bewusst
  erhöhen.

Die 21 Installer-Gegenproben (`installer/tests/counter-check-*.sh`) laufen
weiterhin nicht in der CI: vier von ihnen brauchen lokal über 300 s. Nur
`counter-check-rust.sh` und `counter-check-sohelper.sh` sind verdrahtet.

### Der Rust-Job läuft nur bei echter Änderung

Ein arm64-Runner, `cargo test`, `cargo deny` und ein Release-Build kosten
Minuten und Token. Bei einem reinen Doku-Commit ändert sich am Binary
nichts — das Ergebnis ist im Voraus bekannt, und Modul 55 hält über
`state/rust-stand` (Commit, Hash des `rust/`-Baums, Version) ohnehin still.

Deshalb liegt der Job in einem **eigenen Workflow mit Pfadfilter**
(`rust/**`, `VERSION`, die Workflow-Datei selbst). Die Auswahl trifft
GitHub **vor** dem Start des Runners; ein Vorschalt-Job in `tests.yml`
hätte den Runner schon bezahlt. `VERSION` gehört dazu, weil das Binary seine
Version im Namen trägt und eine neue `VERSION` die Stillhalte-Regel aufhebt.

Ein Lauf dieses Workflows ist damit **immer** eine echte Änderung. Gebaut
und geprüft wird jederzeit; **veröffentlicht** wird nur auf Wunsch
(`workflow_dispatch` mit `prerelease: true`) — der Installer nimmt das
Binary aus `gateway/` im Repo und braucht kein Prerelease (11.11.2026).

Von Hand geht es weiterhin jederzeit — `workflow_dispatch` ignoriert
Pfadfilter:

```sh
gh workflow run rust.yml --ref entwicklung
```

Der Syntaxlauf ist kein Formalismus. Ein Modul, das kein Test aufruft,
fällt sonst erst auf dem Gerät auf — und dort womöglich mitten in einer
Installation.

### Der Trockenlauf-Job ist der wichtigste

Er prüft eine Zusage, die sonst niemand prüft: dass `--dry-run` wirklich
nichts ändert. Konkret wird die Bootkonfiguration vorher und nachher
verglichen, **und** kontrolliert, dass keine Sicherungsdatei entstanden
ist. Eine Sicherung im Trockenlauf wäre selbst eine Änderung — genau der
Fehler, den der erste Lauf auf echter Hardware hatte.

## Der Token braucht den `workflow`-Scope

Ohne ihn lehnt GitHub jeden Push ab, der eine Workflow-Datei anfasst
(`tests.yml` oder `rust.yml`):

```
refusing to allow an OAuth App to create or update workflow
.github/workflows/tests.yml without `workflow` scope
```

Zwei Fallen, die dabei Zeit kosten:

**Ein `gho_`-Token lässt sich in den Einstellungen nicht bearbeiten.** Er
entsteht beim CLI-Login und taucht unter *Developer settings → Tokens* gar
nicht auf — nur unter *Applications → Authorized OAuth Apps*, und dort
kann man ihn ausschließlich widerrufen. Wer dort nach Häkchen sucht,
sucht vergeblich.

**`gh auth refresh` verweigert, solange eine Token-Variable gesetzt ist:**

```
The value of the GITHUB_TOKEN environment variable is being used for
authentication. To refresh credentials stored in GitHub CLI, first clear
the value from the environment.
```

`gh` kann keinen Token auffrischen, der ihm nicht gehört. Lösung: die
Variablen für genau diesen Aufruf ausblenden.

```sh
env -u GITHUB_TOKEN -u GH_TOKEN gh auth refresh -h github.com -s workflow
```

**Danach liegt der neue Token in `~/.config/gh/hosts.yml`, die
Umgebungsvariable bleibt alt.** Wer weiter blind die Variable benutzt,
merkt nichts — die Anmeldung klappt ja, nur der Workflow-Push scheitert
erneut. Deshalb wählt der Bootstrap den Token mit den *mehr* Rechten,
nicht den aus einer festen Quelle.

## Vor dem Push lokal prüfen

Eine Pipeline, die erst auf GitHub rot wird, kostet einen Umlauf und
verrät nichts, was man nicht vorher hätte wissen können. Was der Workflow
ausführt, lässt sich vorher ausführen:

```sh
# Python
for t in tests/test_*.py; do PYTHONPATH=src python3 "$t" || echo "ROT: $t"; done
python3 tools/check-globals.py src/ tests/ tools/

# Rust
(cd rust && cargo test && cargo deny check)

# Installer
cd installer && sh run-tests.sh

# Trockenlauf gegen erfundenes Wurzelverzeichnis
R=$(mktemp -d); mkdir -p "$R/proc/device-tree" "$R/etc" "$R/boot/firmware"
printf 'raspberrypi,model-zero-2-w\0' > "$R/proc/device-tree/compatible"
printf 'ID=debian\n' > "$R/etc/os-release"; : > "$R/boot/firmware/config.txt"
CHIMERA_ROOT="$R" CHIMERA_MODE=dry CHIMERA_ANZEIGE=whisplay \
  sh modules/40-anzeige.sh
```

## Was die CI nicht leistet

**Sie ersetzt keinen Lauf auf der Zielhardware.** Alles, was in der
Pipeline grün ist, lief auf einem x86-Rechner ohne SPI, ohne I2S und ohne
HAT. Die Fehler, die dieses Projekt bisher am meisten gekostet haben —
fehlendes `make` auf DietPi, ein Nachweis der von Gruppenrechten abhängt,
ein EEPROM das nicht programmiert ist — hätte keine CI gefunden.

Sie fängt Regressionen ab. Befunde kommen vom Gerät.
