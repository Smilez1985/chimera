"""Gleichheit: die Python-Schranke und der Ausführer (`chimera-sohelper`).

DESIGN, Regel „Wer prüft, führt aus" — „Gegenprobe: die bestehenden Fälle
laufen **gegen den Prozess**, nicht gegen eine nachgebaute Prüfung."

Warum dieser Test: `agent/safety.py` (Python) und `rust/crates/sohelper`
(Rust) prüfen dasselbe. Zwei Umsetzungen derselben Regel können in
Randfällen auseinanderlaufen — und `shlex.split` gegen sein Rust-Gegenstück
ist genau so ein Randfall. Verglichen wird deshalb das **Urteil** (ja/nein)
und der **Text** der Ablehnung, nicht der Quelltext.

Der Test braucht gebaute Binaries. Fehlen sie, wird er übersprungen und
sagt das (kein stiller Erfolg): `CHIMERA_RUNNER_BIN`/`CHIMERA_SOHELPER_BIN`
oder `rust/target/release/<name>` oder `sohelper/<name>-aarch64`.

ZWEI ROLLEN, ZWEI BINARIES (seit 13.12.2026): Bis 12.12. lief der Vergleich
gegen EIN Binary in der Rolle `alle` -- die Rolle ist mit 25f68f0 entfallen
("die Rolle steckt im Binary, `_ => false`"). Seither gilt:
  - die Befehls- und Zerlegungs-Gleichheit laeuft gegen `chimera-runner`
    (Rolle `run`),
  - die Pfad-Operationen `read`/`write`/`list` gibt es in KEINER Rolle mehr.
    Sie standen nie in `rolle_erlaubt`, sie lebten von `_ => true`; der
    Python-Dienst sendet sie auch nicht. Geprueft wird deshalb die GRENZE:
    beide Binaeries muessen sie abweisen -- und `ssh` im Runner, `run` im
    Schluessel-Binary ebenso. Ein Test auf eine verschwundene Op sichert
    nichts; ein Test auf die Grenze haelt auch, wenn spaeter etwas dazukommt.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chimera.agent.safety import (  # noqa: E402
    Limits, Rejected, check_command, safe_path,
)

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def check(m, got, want):
    ok(m) if got == want else bad(f"{m} — erwartet {want!r}, bekam {got!r}")


def binary(env: str, name: str) -> Path | None:
    for kandidat in (
        os.environ.get(env),
        ROOT / "rust" / "target" / "release" / name,
        ROOT / "rust" / "target" / "debug" / name,
        ROOT / "sohelper" / f"{name}-aarch64",
    ):
        if kandidat and Path(kandidat).is_file():
            p = Path(kandidat)
            p.chmod(0o755)
            return p
    return None


class NichtAusfuehrbar(RuntimeError):
    """Das Binary laeuft auf dieser Maschine nicht (fremde Architektur)."""


def _gateway_attrappe(pfad: Path):
    """Ein Gateway, das alles erlaubt -- nur für den Regeln-Vergleich."""
    import socket
    import threading

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(pfad))
    srv.listen(8)

    def bedienen():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            with c:
                roh = c.makefile("rwb")
                if not roh.readline():
                    continue
                roh.write(b'{"ok": true, "erlaubt": true, "grund": "Test"}\n')
                roh.flush()

    threading.Thread(target=bedienen, daemon=True).start()
    return srv


class Ausfuehrer:
    """Ein laufender Ausführer in einem erfundenen Arbeitsordner."""

    def __init__(self, prog: Path):
        # Erst fragen, ob das Binary hier ueberhaupt laufen kann: Ein
        # aarch64-Binary auf einem x86-Runner endet mit "Exec format error" —
        # das ist kein Gleichheitsbefund, sondern ein fehlender Prüfling.
        try:
            probe = subprocess.run([str(prog), "--version"], capture_output=True,
                                   text=True, timeout=60)
        except OSError as exc:
            raise NichtAusfuehrbar(f"{prog}: {exc}") from exc
        if probe.returncode != 0:
            raise NichtAusfuehrbar(f"{prog} --version: rc {probe.returncode}")
        self.dir = Path(tempfile.mkdtemp(prefix="sohelper-gleich-"))
        self.arbeit = self.dir / "arbeit"
        self.arbeit.mkdir()
        self.socket = self.dir / "s.sock"
        # Seit Stufe 3 der Freigaben fragt der Ausführer vor jeder Ausführung
        # das Gateway (12.11.). Für den Regeln-Vergleich antwortet hier eine
        # Attrappe mit "erlaubt": Gemessen werden die harten Regeln, nicht
        # die Freigabe -- die hat ihre eigenen Tests.
        self.tor = self.dir / "gateway.sock"
        self._tor = _gateway_attrappe(self.tor)
        self.proc = subprocess.Popen(
            [str(prog), "--socket", str(self.socket), "--arbeit", str(self.arbeit),
             "--tor", str(self.tor)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        for _ in range(100):
            if self.socket.exists():
                break
            time.sleep(0.02)
        else:
            raise SystemExit("Ausführer hat keinen Socket angelegt")

    def frage(self, anfrage: dict) -> dict:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(20)
            s.connect(str(self.socket))
            s.sendall(json.dumps(anfrage).encode() + b"\n")
            roh = b""
            while not roh.endswith(b"\n"):
                teil = s.recv(65536)
                if not teil:
                    break
                roh += teil
        return json.loads(roh.decode())

    def schliessen(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.dir, ignore_errors=True)


# --- Befehle: Urteil und Text --------------------------------------------
# Je Fall: Befehl, und was die Python-Seite meint (aus der Python-Seite
# selbst geholt, nicht hier nachgeschrieben).
BEFEHLE = [
    "ls -la",
    "echo hallo",
    "git status",
    "cat notes.txt",
    "sudo ls",
    "su -",
    "doas id",
    "pkexec id",
    "sh -c ls",
    "bash -c 'rm -rf x'",
    "python3 -c print(1)",
    "cat /etc/passwd | mail",
    "echo x > /etc/hosts",
    "ls; rm -rf /",
    "ls && rm x",
    "echo `id`",
    "echo $(id)",
    "echo a\necho b",
    "rm -rf /",
    "rm -rf ~",
    "rm -rf /tmp/foo",
    "grep mkfs datei",
    "echo dd if=",
    "env sudo rm -rf /",
    "chmod -R 777 /",
    "dd if=/dev/zero of=/dev/sda",
    "dd if=/dev/zero of=/tmp/abbild bs=1M count=1",
    "mkfs.ext4 /dev/sdb",
    "curl https://example.com",
    "wget https://example.com",
    "ssh host",
    "scp a b",
    "", "   ",
    "echo 'unclosed",
]


def befehle_vergleichen(a: Ausfuehrer):
    print("\n== Befehle: Urteil und Begründung ==")
    for cmd in BEFEHLE:
        # Python-Seite: dieselbe Funktion, die der Dienst heute benutzt.
        try:
            check_command(cmd, Limits())
            py_ok, py_text = True, ""
        except Rejected as exc:
            py_ok, py_text = False, str(exc)

        antwort = a.frage({"op": "run", "command": cmd})
        rs_ok = bool(antwort.get("ok"))
        rs_text = "" if rs_ok else antwort["fehler"]["text"]

        name = f"run {cmd!r}"
        if py_ok != rs_ok:
            bad(f"{name}: Python {'ja' if py_ok else 'nein'}, Rust {'ja' if rs_ok else 'nein'}"
                + (f" (Rust: {rs_text})" if rs_text else ""))
            continue
        if py_ok:
            ok(f"{name}: beide lassen durch")
        elif py_text != rs_text:
            bad(f"{name}: beide lehnen ab, aber Text verschieden — "
                f"Python {py_text!r}, Rust {rs_text!r}")
        else:
            ok(f"{name}: beide lehnen ab, gleicher Text")


# --- Zerlegen: Anführungszeichen und Backslash ---------------------------
# Ein Befehl, dessen Ausgabe das Zerlegen zeigt. Verglichen wird die Ausgabe
# mit dem, was `shlex.split` liefert — nicht eine hier abgeschriebene Liste.
# Das Format steht seit 29.11. in Anfuehrungszeichen: ungeschuetzte
# Shell-Zeichen werden jetzt auch *innerhalb* eines Wortes abgelehnt (sonst
# rutschte `ls; rm -rf /` durch, weil das Semikolon am Wort klebt). Ein
# Zeichen in Anfuehrungszeichen bleibt erlaubt -- genau das prueft dieser
# Block weiterhin.
ZERLEGEN = [
    "printf '%s|' \"a b\" c",
    "printf '%s|' a\\ b c",
    "printf '%s|' '' x",
    "printf '%s|' \"x'y\" z",
    "printf '%s|' -n --flag=1 wert",
]


def zerlegen_vergleichen(a: Ausfuehrer):
    print("\n== Zerlegen wie shlex.split(posix=True) ==")
    for cmd in ZERLEGEN:
        import shlex
        try:
            argv = shlex.split(cmd, posix=True)
        except ValueError as exc:  # pragma: no cover - kommt hier nicht vor
            bad(f"{cmd!r}: Python zerlegt nicht ({exc})")
            continue
        # Erwartet wird nur die Ausgabe von printf mit genau diesen Argumenten.
        # argv[1] ist das Format fuer printf; verglichen wird, was an
        # Argumenten dahinter ankommt (genau die Zerlegung).
        # printf wiederholt sein Format fuer jedes weitere Argument:
        # aus n Argumenten wird "a|b|c|". Damit zeigt die Ausgabe genau die
        # Zerlegung, ohne dass hier eine Soll-Liste abgeschrieben wird.
        erwartet = "|".join(argv[2:]) + "|"
        antwort = a.frage({"op": "run", "command": cmd})
        if not antwort.get("ok"):
            bad(f"run {cmd!r}: abgelehnt — {antwort['fehler']['text']}")
            continue
        ist = antwort["text"].strip().splitlines()[0] if antwort["text"].strip() else ""
        check(f"run {cmd!r}: gleiche Argumente", ist, erwartet)


# --- Pfade: read, write, list -------------------------------------------
def grenzen_vergleichen(runner: "Ausfuehrer", schluessel: "Ausfuehrer"):
    """Die Rollengrenze selbst -- nicht das Vorhandensein einzelner Ops.

    Bis 12.12. liefen hier 55 Faelle gegen `read`/`write`/`list` in der Rolle
    `alle`. Diese Rolle ist mit 25f68f0 entfallen und die drei Ops mit ihr:
    kein Python-Aufrufer sendet sie, `rolle_erlaubt()` nennt sie in keiner
    Rolle. Ein Test auf eine verschwundene Op waere gruen und wertlos --
    geprueft wird deshalb, dass die GRENZE haelt.
    """
    print("\n== Grenzen: was eine Rolle nicht darf, darf sie ueber keinen Weg ==")
    abgewiesen = [
        (runner, "run", "read", {"op": "read", "path": "x"}),
        (runner, "run", "write", {"op": "write", "path": "x", "inhalt": "y"}),
        (runner, "run", "list", {"op": "list", "path": ""}),
        (runner, "run", "ssh", {"op": "ssh", "host": "beispiel"}),
        (schluessel, "ssh", "run", {"op": "run", "command": "echo hallo"}),
        (schluessel, "ssh", "read", {"op": "read", "path": "x"}),
        (schluessel, "ssh", "write", {"op": "write", "path": "x", "inhalt": "y"}),
        (schluessel, "ssh", "list", {"op": "list", "path": ""}),
    ]
    for a, rolle, op, anfrage in abgewiesen:
        antwort = a.frage(anfrage)
        if antwort.get("ok"):
            bad(f"{rolle}-Binary fuehrt {op!r} AUS -- die Grenze haelt nicht")
            continue
        text = antwort.get("fehler", {}).get("text", "")
        if "Rolle" in text:
            ok(f"{rolle}-Binary weist {op!r} ab (Rolle)")
        else:
            bad(f"{rolle}-Binary weist {op!r} ab, aber nicht mit der Rolle: {text!r}")

    # Und die Gegenprobe zur Gegenprobe: die erlaubte Op der eigenen Rolle
    # muss durchgehen, sonst misst die Grenze nur, dass alles kaputt ist.
    antwort = runner.frage({"op": "run", "command": "echo grenze-ok"})
    if antwort.get("ok"):
        ok("run-Binary darf 'run' (die Grenze sperrt nicht pauschal)")
    else:
        bad(f"run-Binary darf 'run' nicht: {antwort.get('fehler', {}).get('text')!r}")


def main() -> int:
    print("== Gleichheit: safety.py gegen den Ausfuehrer (zwei Rollen) ==")
    runner_prog = binary("CHIMERA_RUNNER_BIN", "chimera-runner")
    schluessel_prog = binary("CHIMERA_SOHELPER_BIN", "chimera-sohelper")
    if runner_prog is None or schluessel_prog is None:
        print("  übersprungen: es fehlt mindestens ein Binary")
        print("  (bauen: cargo build --release --features schlussel,laeufer)")
        return 0
    print(f"  run: {runner_prog}\n  ssh: {schluessel_prog}")
    try:
        runner = Ausfuehrer(runner_prog)
        schluessel = Ausfuehrer(schluessel_prog)
    except NichtAusfuehrbar as exc:
        print(f"  übersprungen: {exc}")
        print("  (ein fremdarchitektonisches Binary ist kein Gleichheitsbefund)")
        return 0
    try:
        befehle_vergleichen(runner)
        zerlegen_vergleichen(runner)
        grenzen_vergleichen(runner, schluessel)
    finally:
        runner.schliessen()
        schluessel.schliessen()
    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
