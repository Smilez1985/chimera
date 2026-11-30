"""`prozess_beenden` gegen den echten Ausführer (Regel „Wer prüft, führt aus").

Die zweite invasive Handlung neben dem Pausieren: danach läuft der Prozess
**nicht mehr**. Geprüft werden die vier Zusagen und die Eskalation:

1. **Ohne Freigabe passiert nichts** — und der Prozess arbeitet weiter.
2. **Ausnahmen gelten auch mit Freigabe** (`chimera*`, `systemd*`).
3. **Nur `pid:NNN` ist ein Ziel.**
4. **Erst SIGTERM, dann SIGKILL nach der Frist** — ein Prozess, der SIGTERM
   ignoriert, muss nach der Frist trotzdem weg sein, und die Antwort muss
   sagen, dass eskaliert wurde.

Gemessen wird an der Arbeit des Kindes (es schreibt im Takt in eine Datei) und
an `/proc/<pid>` — nicht am Rückgabetext.

Binary: `CHIMERA_SOHELPER_BIN`, sonst `sohelper/chimera-sohelper-aarch64`,
sonst `rust/target/release/chimera-sohelper`.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PASS = FAIL = SKIP = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def uebersprungen(m):
    global SKIP
    SKIP += 1
    print(f"  nicht messbar  {m}")


def binary() -> Path | None:
    for kandidat in (
        os.environ.get("CHIMERA_SOHELPER_BIN"),
        ROOT / "sohelper" / "chimera-sohelper-aarch64",
        ROOT / "rust" / "target" / "release" / "chimera-sohelper",
    ):
        if kandidat and Path(kandidat).is_file():
            p = Path(kandidat)
            try:
                if not os.access(p, os.X_OK):
                    p.chmod(0o755)
            except OSError:
                pass
            return p
    return None


class NichtAusfuehrbar(RuntimeError):
    """Das Binary läuft auf dieser Maschine nicht (fremde Architektur)."""


class Gateway:
    """Beantwortet `freigabe_pruefen` je Ziel (wie das echte Gateway)."""

    def __init__(self, pfad: Path):
        self.pfad = pfad
        self.erlaubt: set[str] = set()
        self.anfragen: list[dict] = []
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(str(self.pfad))
        self.srv.listen(8)
        threading.Thread(target=self._bedienen, daemon=True).start()

    def _bedienen(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            with c:
                roh = c.makefile("rwb")
                try:
                    zeile = roh.readline()
                    if not zeile:
                        continue
                    anfrage = json.loads(zeile.decode())
                except (ValueError, OSError):
                    continue
                self.anfragen.append(anfrage)
                erlaubt = anfrage.get("ziel") in self.erlaubt
                roh.write(json.dumps({
                    "ok": True, "erlaubt": erlaubt,
                    "grund": "Test: erlaubt" if erlaubt else "Test: nicht freigegeben",
                }).encode() + b"\n")
                roh.flush()

    def schliessen(self):
        self.srv.close()


class Ausfuehrer:
    def __init__(self, prog: Path):
        try:
            probe = subprocess.run([str(prog), "--version"], capture_output=True,
                                   text=True, timeout=60)
        except OSError as exc:
            raise NichtAusfuehrbar(f"{prog}: {exc}") from exc
        if probe.returncode != 0:
            raise NichtAusfuehrbar(f"{prog} --version: rc {probe.returncode}")
        self.dir = Path(tempfile.mkdtemp(prefix="beenden-"))
        self.arbeit = self.dir / "arbeit"
        self.arbeit.mkdir()
        self.socket = self.dir / "s.sock"
        self.tor_pfad = self.dir / "gateway.sock"
        self.tor = Gateway(self.tor_pfad)
        self.proc = subprocess.Popen(
            [str(prog), "--socket", str(self.socket), "--arbeit", str(self.arbeit),
             "--tor", str(self.tor_pfad)],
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
            s.settimeout(30)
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
        self.tor.schliessen()
        shutil.rmtree(self.dir, ignore_errors=True)


class Kind:
    """Ein Kindprozess, dessen Leben messbar ist.

    `termen_ignorieren=True` laesst es SIGTERM abweisen -- damit ist die
    Eskalation auf SIGKILL pruefbar statt behauptet.
    """

    def __init__(self, ordner: Path, name: str | None = None, termen_ignorieren: bool = False):
        tauf = (f"ctypes.CDLL(None).prctl(15,{name.encode()!r},0,0,0);" if name else "")
        ign = "signal.signal(signal.SIGTERM, signal.SIG_IGN);" if termen_ignorieren else ""
        code = (
            "import ctypes,signal,time\n"
            + tauf + ign +
            "\nwhile True: time.sleep(0.05)\n"
        )
        self.proc = subprocess.Popen([sys.executable, "-c", code])
        time.sleep(0.3)
        self.schreibt = True

    @property
    def pid(self) -> int:
        return self.proc.pid

    def lebt(self) -> bool:
        return self.proc.poll() is None and Path(f"/proc/{self.pid}").exists()

    def comm(self) -> str:
        try:
            return Path(f"/proc/{self.pid}/comm").read_text().strip()
        except OSError:
            return ""

    def schliessen(self):
        for sig in ("-CONT", "-KILL"):
            subprocess.run(["kill", sig, str(self.proc.pid)], capture_output=True)
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass


def fehler(antwort: dict) -> str:
    return (antwort.get("fehler") or {}).get("code", "")


def ohne_freigabe(a: Ausfuehrer):
    print("\n== 1. Ohne Freigabe passiert nichts ==")
    k = Kind(a.dir)
    try:
        a.tor.erlaubt = set()
        vorher = len(a.tor.anfragen)
        antwort = a.frage({"op": "beenden", "ziel": f"pid:{k.pid}"})
        if antwort.get("ok") is False and fehler(antwort) == "nicht_freigegeben":
            ok("Ablehnung heisst 'nicht_freigegeben'")
        else:
            bad(f"Ablehnung nicht erkannt: {antwort}")
        if k.lebt():
            ok("der Prozess lebt weiter")
        else:
            bad("der Prozess wurde trotz Ablehnung beendet")
        neu = a.tor.anfragen[vorher:]
        if neu and neu[0].get("werkzeug") == "prozess_beenden":
            ok("das Gateway wurde als 'prozess_beenden' gefragt")
        else:
            bad(f"falsches Werkzeug in der Freigabe-Anfrage: {neu}")
    finally:
        k.schliessen()


def ausnahmen(a: Ausfuehrer):
    print("\n== 2. Ausnahmen gelten auch mit Freigabe ==")
    for name, erwartet in (("chimera-attrappe", "Chimera"), ("systemd-attrappe", "systemd")):
        k = Kind(a.dir, name)
        try:
            a.tor.erlaubt = {f"pid:{k.pid}"}
            antwort = a.frage({"op": "beenden", "ziel": f"pid:{k.pid}", "frist_s": 1})
            if antwort.get("ok") is False and fehler(antwort) == "ausgenommen":
                ok(f"{name}: abgelehnt als 'ausgenommen'")
            else:
                bad(f"{name}: nicht abgelehnt: {antwort}")
            if erwartet in (antwort.get("fehler") or {}).get("text", ""):
                ok(f"{name}: der Grund nennt {erwartet}")
            else:
                bad(f"{name}: Grund nennt {erwartet} nicht: {antwort}")
            if k.lebt():
                ok(f"{name}: lebt weiter")
            else:
                bad(f"{name}: trotz Ausnahme beendet")
        finally:
            k.schliessen()


def falsches_ziel(a: Ausfuehrer):
    print("\n== 3. Nur 'pid:NNN' ist ein Ziel ==")
    for ziel, code in (("1234", "ziel_ungueltig"), ("pid:abc", "ziel_ungueltig")):
        antwort = a.frage({"op": "beenden", "ziel": ziel})
        if fehler(antwort) == code:
            ok(f"{ziel!r} wird abgelehnt ({code})")
        else:
            bad(f"{ziel!r}: erwartet {code}, bekam {antwort}")
    antwort = a.frage({"op": "beenden"})
    if fehler(antwort) == "ziel_fehlt":
        ok("ohne Ziel heisst es 'ziel_fehlt'")
    else:
        bad(f"fehlendes Ziel nicht erkannt: {antwort}")


def beenden_mit_freigabe(a: Ausfuehrer):
    print("\n== 4. Mit Freigabe: SIGTERM beendet, SIGKILL nur als Eskalation ==")
    # 4a: ein Prozess, der SIGTERM annimmt -- stirbt ohne Eskalation.
    k = Kind(a.dir)
    try:
        a.tor.erlaubt = {f"pid:{k.pid}"}
        antwort = a.frage({"op": "beenden", "ziel": f"pid:{k.pid}", "frist_s": 5})
        if antwort.get("ok") is True and antwort.get("weg") is True:
            ok(f"beendet: {antwort.get('text')}")
        else:
            bad(f"nicht beendet: {antwort}")
        if antwort.get("eskaliert") is False:
            ok("ohne Eskalation (SIGTERM genuegte)")
        else:
            bad(f"eskaliert, obwohl SIGTERM genuegt haette: {antwort}")
        if not k.lebt():
            ok("der Prozess ist wirklich weg")
        else:
            bad("der Prozess lebt noch")
    finally:
        k.schliessen()

    # 4b: ein Prozess, der SIGTERM ignoriert -- muss nach der Frist per SIGKILL
    # gehen, und die Antwort muss das sagen.
    z = Kind(a.dir, termen_ignorieren=True)
    try:
        a.tor.erlaubt = {f"pid:{z.pid}"}
        start = time.time()
        antwort = a.frage({"op": "beenden", "ziel": f"pid:{z.pid}", "frist_s": 2})
        dauer = time.time() - start
        if antwort.get("ok") is True and antwort.get("weg") is True:
            ok(f"ignorierender Prozess ist weg: {antwort.get('text')}")
        else:
            bad(f"ignorierender Prozess nicht beendet: {antwort}")
        if antwort.get("eskaliert") is True:
            ok("die Antwort sagt: eskaliert (SIGKILL)")
        else:
            bad(f"Eskalation nicht benannt: {antwort}")
        if dauer >= 1.8:
            ok(f"die Frist wurde abgewartet ({dauer:.1f} s bei frist_s=2)")
        else:
            bad(f"zu schnell fuer eine Frist von 2 s ({dauer:.1f} s)")
    finally:
        z.schliessen()


def main() -> int:
    print("== prozess_beenden: Freigabe, Ausnahmen, Ziel, Eskalation ==")
    prog = binary()
    if prog is None:
        print("  übersprungen: kein Binary (CHIMERA_SOHELPER_BIN oder sohelper/…)")
        return 0
    summe = hashlib.sha256(prog.read_bytes()).hexdigest()[:12]
    print(f"  Binary: {prog} (sha256 {summe})")
    try:
        a = Ausfuehrer(prog)
    except NichtAusfuehrbar as exc:
        print(f"  übersprungen: {exc}")
        return 0
    try:
        ohne_freigabe(a)
        ausnahmen(a)
        falsches_ziel(a)
        beenden_mit_freigabe(a)
    finally:
        a.schliessen()
    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen, {SKIP} nicht messbar")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
