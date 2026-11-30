"""`prozess_pausieren` gegen den echten Ausführer (Regel „Wer prüft, führt aus").

Warum dieser Test: `prozess_pausieren` ist der einzige **invasive** Weg, den
Chimera hat — er kann einen fremden Prozess anhalten. Vier Zusagen stehen
davor, und jede kann still brechen:

1. **Ohne Freigabe passiert nichts.** Die Freigabe wird im Gateway je
   **Ziel** gefragt; eine Ablehnung muss den Prozess weiterlaufen lassen.
2. **Ausnahmen gelten.** PID 1, `chimera*`, `systemd*`, Kernel-Threads und
   Prozesse ohne Namen werden abgelehnt — auch *mit* Freigabe.
3. **Das Ziel muss `pid:NNN` sein.** Eine nackte Zahl ist keine Freigabe;
   sie würde sonst irgendeinen Prozess treffen.
4. **`-CONT` ist genauso geschützt wie `-STOP`.**

Geprüft wird gegen den **laufenden** `chimera-sohelper`, nicht gegen eine
nachgebaute Prüfung. Ob ein Prozess wirklich steht, wird **an seiner Arbeit**
gemessen (er schreibt im Takt in eine Datei), nicht am Rückgabetext: „ok"
sagt der Ausführer auch dann, wenn nichts wirkt.

Die Operation heißt auf der Leitung `pausieren`; der **Werkzeugname** in der
Freigabe heißt `prozess_pausieren`. Beides steht hier, damit die Namen nicht
auseinanderlaufen.

**Grenze der Umgebung:** unter PRoot (Sandbox) kommt `SIGSTOP` nicht beim
Guest an — der Kindprozess schreibt weiter. Das ist keine Aussage über den
Dienst, sondern über den Prüfstand; der Test erkennt es am Anfang mit einer
Probe und sagt dann laut „Effekt nicht messbar" statt grün zu werden. Am Pi
(echter Kernel) läuft dieselbe Prüfung durch.

Binary: `CHIMERA_SOHELPER_BIN`, sonst `sohelper/chimera-sohelper-aarch64`
(das am Gerät abgelegte), sonst `rust/target/release/chimera-sohelper`.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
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
                # Nur wenn noetig und erlaubt: am Geraet gehoert das Binary
                # root, der Test laeuft als dietpi (27.11. gelernt).
                if not os.access(p, os.X_OK):
                    p.chmod(0o755)
            except OSError:
                pass
            return p
    return None


class NichtAusfuehrbar(RuntimeError):
    """Das Binary läuft auf dieser Maschine nicht (fremde Architektur)."""


# --- Das Gateway als Attrappe --------------------------------------------
class Gateway:
    """Beantwortet `freigabe_pruefen` nach einer festen Erlaubnis-Menge.

    Wie das echte Gateway vergibt sie Freigaben **je Ziel**: nur was in
    `erlaubt` steht, gilt. Jede Anfrage wird mitgeschrieben — damit ist
    belegbar, dass gefragt wurde und womit.
    """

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
        self.dir = Path(tempfile.mkdtemp(prefix="pausieren-"))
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
        self.tor.schliessen()
        shutil.rmtree(self.dir, ignore_errors=True)


# --- Ein Kindprozess, dessen Arbeit messbar ist --------------------------
class Kind:
    """Schreibt im Takt in eine Datei. Steht er, wächst die Datei nicht mehr.

    Der Name (`comm`) lässt sich nicht über den Dateinamen setzen — eine
    umbenannte BusyBox verweigert den Dienst („unknown program") —, sondern
    über `prctl(PR_SET_NAME)`: der Prozess tauft sich nach dem `exec` selbst.
    """

    def __init__(self, ordner: Path, name: str | None = None):
        self.datei = ordner / f"takt-{name or 'sleep'}-{time.time_ns()}.txt"
        tauf = (f"import ctypes;ctypes.CDLL(None).prctl(15,{name.encode()!r},0,0,0);"
                if name else "")
        code = (tauf + "import time\n"
                "f=open(%r,'a')\n"
                "while True:\n"
                "    f.write('x'); f.flush(); time.sleep(0.05)\n" % str(self.datei))
        self.proc = subprocess.Popen([sys.executable, "-c", code])
        for _ in range(200):  # warten, bis er wirklich schreibt
            if self.datei.exists() and self.datei.stat().st_size > 0:
                break
            if self.proc.poll() is not None:
                raise SystemExit(f"Kindprozess sofort beendet: rc {self.proc.returncode}")
            time.sleep(0.01)
        self.schreibt = self._groesse()

    @property
    def pid(self) -> int:
        return self.proc.pid

    def _groesse(self) -> int:
        try:
            return self.datei.stat().st_size
        except OSError:
            return 0

    def arbeitet(self, warte: float = 0.4) -> bool:
        vorher = self._groesse()
        time.sleep(warte)
        return self._groesse() > vorher

    def comm(self) -> str:
        try:
            return Path(f"/proc/{self.pid}/comm").read_text().strip()
        except OSError:
            return ""

    def schliessen(self):
        for sig in ("-CONT", "-TERM", "-KILL"):
            subprocess.run(["kill", sig, str(self.proc.pid)], capture_output=True)
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        self.datei.unlink(missing_ok=True)


def fehler(antwort: dict) -> str:
    return (antwort.get("fehler") or {}).get("code", "")


def text(antwort: dict) -> str:
    return (antwort.get("fehler") or {}).get("text", "")


def stop_wirkt(ordner: Path) -> bool:
    """Kann dieser Prüfstand einen Prozess überhaupt anhalten?

    Unter PRoot kommt `SIGSTOP` nicht beim Guest an. Ein Test, der das nicht
    merkt, meldet „angehalten" auf einem unveränderten Prozess — oder, mit
    Zustandsprüfung, einen Fehler, der keiner ist.
    """
    k = Kind(ordner)
    try:
        subprocess.run(["kill", "-STOP", str(k.pid)], capture_output=True)
        time.sleep(0.3)
        steht = not k.arbeitet(0.4)
        subprocess.run(["kill", "-CONT", str(k.pid)], capture_output=True)
        return steht
    finally:
        k.schliessen()


# --- Die vier Zusagen ----------------------------------------------------
def ohne_freigabe(a: Ausfuehrer, ordner: Path):
    print("\n== 1. Ohne Freigabe passiert nichts ==")
    k = Kind(ordner)
    try:
        a.tor.erlaubt = set()  # gar nichts freigegeben
        vorher = len(a.tor.anfragen)
        antwort = a.frage({"op": "pausieren", "ziel": f"pid:{k.pid}"})
        if antwort.get("ok") is False and fehler(antwort) == "nicht_freigegeben":
            ok("Ablehnung heisst 'nicht_freigegeben'")
        else:
            bad(f"Ablehnung nicht erkannt: {antwort}")
        if k.arbeitet():
            ok("der Prozess arbeitet weiter")
        else:
            bad("der Prozess wurde trotz Ablehnung angehalten")
        neu = a.tor.anfragen[vorher:]
        if neu and neu[0].get("werkzeug") == "prozess_pausieren":
            ok("das Gateway wurde als 'prozess_pausieren' gefragt")
        else:
            bad(f"das Gateway wurde nicht (richtig) gefragt: {neu}")
        if neu and neu[0].get("ziel") == f"pid:{k.pid}":
            ok("die Freigabe wurde fuer genau dieses Ziel gefragt")
        else:
            bad(f"falsches Ziel in der Freigabe-Anfrage: {neu}")
    finally:
        k.schliessen()


def ausnahmen(a: Ausfuehrer, ordner: Path):
    print("\n== 2. Ausnahmen gelten auch mit Freigabe ==")
    for name, erwartet in (
        ("chimera-attrappe", "Chimera"),
        ("systemd-attrappe", "systemd"),
    ):
        k = Kind(ordner, name)
        try:
            if not k.comm().startswith(name[:15]):
                uebersprungen(f"{name}: comm liess sich nicht setzen ({k.comm()!r})")
                continue
            a.tor.erlaubt = {f"pid:{k.pid}"}  # Freigabe liegt vor!
            antwort = a.frage({"op": "pausieren", "ziel": f"pid:{k.pid}"})
            if antwort.get("ok") is False and fehler(antwort) == "ausgenommen":
                ok(f"{name} ({k.comm()}): abgelehnt als 'ausgenommen'")
            else:
                bad(f"{name}: nicht abgelehnt: {antwort}")
            if erwartet in text(antwort):
                ok(f"{name}: der Grund nennt {erwartet}")
            else:
                bad(f"{name}: Grund nennt {erwartet} nicht: {text(antwort)!r}")
            if k.arbeitet():
                ok(f"{name}: arbeitet weiter")
            else:
                bad(f"{name}: trotz Ausnahme angehalten")
        finally:
            k.schliessen()


def falsches_ziel(a: Ausfuehrer, ordner: Path):
    print("\n== 3. Nur 'pid:NNN' ist ein Ziel ==")
    k = Kind(ordner)
    try:
        # Eine nackte PID ist ein anderes Ziel als 'pid:NNN' — und eine
        # Freigabe, die auf 'pid:NNN' lautet, deckt sie nicht.
        a.tor.erlaubt = {f"pid:{k.pid}", str(k.pid)}
        antwort = a.frage({"op": "pausieren", "ziel": str(k.pid)})
        if antwort.get("ok") is False and fehler(antwort) == "ziel_ungueltig":
            ok("eine nackte Zahl wird als 'ziel_ungueltig' abgelehnt")
        else:
            bad(f"nackte Zahl wurde angenommen: {antwort}")
        if k.arbeitet():
            ok("der Prozess arbeitet weiter")
        else:
            bad("der Prozess wurde ueber eine nackte Zahl angehalten")
        antwort = a.frage({"op": "pausieren", "ziel": "pid:keine-zahl"})
        if antwort.get("ok") is False and fehler(antwort) == "ziel_ungueltig":
            ok("'pid:keine-zahl' wird abgelehnt")
        else:
            bad(f"'pid:keine-zahl' wurde angenommen: {antwort}")
        antwort = a.frage({"op": "pausieren"})
        if antwort.get("ok") is False and fehler(antwort) == "ziel_fehlt":
            ok("ohne Ziel heisst es 'ziel_fehlt'")
        else:
            bad(f"fehlendes Ziel nicht erkannt: {antwort}")
        # Ein Ziel, das es nicht gibt: Freigabe ja, Prozess nein.
        a.tor.erlaubt = {"pid:999999"}
        antwort = a.frage({"op": "pausieren", "ziel": "pid:999999"})
        if antwort.get("ok") is False and fehler(antwort) == "prozess_weg":
            ok("ein fehlender Prozess heisst 'prozess_weg' (kein stiller Erfolg)")
        else:
            bad(f"fehlender Prozess nicht erkannt: {antwort}")
    finally:
        k.schliessen()


def fortsetzen(a: Ausfuehrer, ordner: Path, effekt: bool):
    print("\n== 4. Anhalten und Fortsetzen, beides nur mit Freigabe ==")
    k = Kind(ordner)
    try:
        a.tor.erlaubt = {f"pid:{k.pid}"}
        antwort = a.frage({"op": "pausieren", "ziel": f"pid:{k.pid}"})
        if antwort.get("ok") is True and antwort.get("pid") == k.pid:
            ok("mit Freigabe angehalten: Antwort nennt pid und Namen "
               f"({antwort.get('text')})")
        else:
            bad(f"Anhalten wurde nicht bestaetigt: {antwort}")
        if effekt:
            if not k.arbeitet():
                ok("der Prozess steht wirklich (er schreibt nicht mehr)")
            else:
                bad("der Prozess arbeitet weiter, obwohl 'pausiert' gemeldet wurde")
        else:
            uebersprungen("Wirkung von -STOP (SIGSTOP kommt unter PRoot nicht an)")
        # Fortsetzen ohne Freigabe: es darf nichts passieren.
        a.tor.erlaubt = set()
        antwort = a.frage({"op": "pausieren", "ziel": f"pid:{k.pid}",
                           "fortsetzen": True})
        if antwort.get("ok") is False and fehler(antwort) == "nicht_freigegeben":
            ok("-CONT ohne Freigabe wird abgelehnt")
        else:
            bad(f"-CONT ging ohne Freigabe durch: {antwort}")
        if effekt and not k.arbeitet():
            ok("der Prozess bleibt angehalten")
        elif effekt:
            bad("der Prozess lief ohne Freigabe weiter")
        # Und mit Freigabe wieder los.
        a.tor.erlaubt = {f"pid:{k.pid}"}
        antwort = a.frage({"op": "pausieren", "ziel": f"pid:{k.pid}",
                           "fortsetzen": True})
        if antwort.get("ok") is True and "fortgesetzt" in str(antwort.get("text", "")):
            ok("mit Freigabe fortgesetzt")
        else:
            bad(f"Fortsetzen wurde nicht bestaetigt: {antwort}")
        if effekt:
            if k.arbeitet():
                ok("der Prozess arbeitet wieder")
            else:
                bad("der Prozess arbeitet nach -CONT nicht wieder")
        else:
            uebersprungen("Wirkung von -CONT (unter PRoot nicht messbar)")
    finally:
        k.schliessen()


def main() -> int:
    print("== prozess_pausieren: Freigabe, Ausnahmen, Ziel, -CONT ==")
    prog = binary()
    if prog is None:
        print("  übersprungen: kein Binary "
              "(CHIMERA_SOHELPER_BIN oder sohelper/chimera-sohelper-aarch64)")
        return 0
    summe = hashlib.sha256(prog.read_bytes()).hexdigest()[:12]
    print(f"  Binary: {prog} (sha256 {summe})")
    try:
        a = Ausfuehrer(prog)
    except NichtAusfuehrbar as exc:
        print(f"  übersprungen: {exc}")
        print("  (ein fremdarchitektonisches Binary ist kein Befund)")
        return 0
    try:
        effekt = stop_wirkt(a.dir)
        print(f"  Prüfstand: SIGSTOP wirkt {'ja' if effekt else 'NEIN (PRoot)'}"
              " — die Wirkung wird dann als 'nicht messbar' gezaehlt")
        ohne_freigabe(a, a.dir)
        ausnahmen(a, a.dir)
        falsches_ziel(a, a.dir)
        fortsetzen(a, a.dir, effekt)
    finally:
        a.schliessen()
    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen, {SKIP} nicht messbar")
    if SKIP:
        print("  Achtung: ohne Wirkungsnachweis ist die Aenderung am Prozess "
              "am Geraet zu pruefen (dort laeuft derselbe Test vollstaendig).")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
