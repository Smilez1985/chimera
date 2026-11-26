"""Gegenprobe zu test_prozess_pausieren.py (Regel 9).

Der Test prüft vier Zusagen vor dem einzigen invasiven Weg, den Chimera hat.
Bleibt er grün, weil er nichts prüft, sagt er nichts aus. Hier wird jede der
vier Zusagen einzeln aus dem **Quelltext** entfernt, neu gebaut und der Test
darauf angesetzt — er muss an der erwarteten Stelle rot werden.

Verfälscht wird `rust/crates/sohelper/src/main.rs` (dort steht die Prüfung,
die wirklich entscheidet). Gebaut wird in ein eigenes Zielverzeichnis
(`CARGO_TARGET_DIR`), damit das gute Binary liegen bleibt. Die Quelle wird
**immer** zurückgeschrieben (try/finally), auch wenn der Bau scheitert.

Aufruf: python3 tests/gegenprobe_prozess_pausieren.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUELLE = ROOT / "rust" / "crates" / "sohelper" / "src" / "main.rs"
TEST = ROOT / "tests" / "test_prozess_pausieren.py"
CARGO = os.environ.get("CARGO") or str(Path.home() / ".cargo" / "bin" / "cargo")

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def bauen(ziel: Path) -> Path | None:
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(ziel)
    env["PATH"] = f"{Path(CARGO).parent}:{env.get('PATH', '')}"
    p = subprocess.run(
        [CARGO, "build", "--release", "-p", "chimera-sohelper"],
        cwd=ROOT / "rust", env=env, capture_output=True, text=True,
    )
    if p.returncode != 0:
        print(p.stderr[-1200:])
        return None
    b = ziel / "release" / "chimera-sohelper"
    return b if b.is_file() else None


def lauf(binary: Path | None) -> tuple[int, str]:
    env = dict(os.environ)
    if binary is not None:
        env["CHIMERA_SOHELPER_BIN"] = str(binary)
    p = subprocess.run([sys.executable, str(TEST)], env=env,
                       capture_output=True, text=True, timeout=900)
    return p.returncode, p.stdout + p.stderr


def mutation(name: str, alt: str, neu: str, erwartete_zeile: str, ziel: Path):
    original = QUELLE.read_text(encoding="utf-8")
    if alt not in original:
        bad(f"{name}: Mutationsstelle nicht gefunden")
        return
    try:
        QUELLE.write_text(original.replace(alt, neu, 1), encoding="utf-8")
        b = bauen(ziel)
    finally:
        QUELLE.write_text(original, encoding="utf-8")
    if b is None:
        bad(f"{name}: verfälschte Fassung baut nicht")
        return
    rc, aus = lauf(b)
    if rc == 0:
        bad(f"{name}: Test blieb grün")
    elif erwartete_zeile in aus:
        ok(f"{name}: rot bei '{erwartete_zeile}'")
    else:
        bad(f"{name}: rot, aber nicht an der erwarteten Stelle")
        for zeile in aus.splitlines():
            if "FAIL" in zeile:
                print("       ", zeile.strip())
                break


def main() -> int:
    print("=== Gegenprobe: prozess_pausieren muss die vier Zusagen halten ===")
    if not Path(CARGO).is_file():
        print(f"  übersprungen: kein cargo ({CARGO}) — die Rust-Seite ist nicht baubar")
        return 0

    rc, aus = lauf(None)
    if rc == 0:
        ok("unverändert grün")
        if "nicht messbar" in aus:
            print("       (Hinweis: die Wirkung von -STOP/-CONT ist hier nicht "
                  "messbar; am Gerät laeuft derselbe Test vollstaendig)")
    else:
        bad("unverändert schon rot — Gegenprobe nicht aussagekräftig")
        for zeile in aus.splitlines():
            if "FAIL" in zeile or "übersprungen" in zeile:
                print("       ", zeile.strip())
        return 1

    ziel = Path(tempfile.mkdtemp(prefix="sohelper-paus-gp-"))
    try:
        # G1: Die Ablehnung wird nicht mehr beachtet -- jede Freigabe ist eine
        # Freigabe, auch wenn das Gateway Nein sagt.
        mutation("ohne-freigabe",
                 '                Ok(_) => return antwort_fehler("nicht_freigegeben",\n'
                 '                    "prozess_pausieren ist fuer dieses Ziel nicht freigegeben -- es wird nichts getan."),',
                 '                Ok(_) => {}',
                 "Ablehnung heisst 'nicht_freigegeben'", ziel)

        # G2: Die Ausnahme fuer Chimera selbst faellt weg.
        mutation("chimera-ausnahme",
                 '    if name.starts_with("chimera") {',
                 '    if false && name.starts_with("chimera") {',
                 "chimera-attrappe: nicht abgelehnt", ziel)

        # G3: Eine nackte PID gilt als Ziel -- irgendein Prozess waere es dann.
        mutation("nackte-pid",
                 'let Some(pid) = ziel.strip_prefix("pid:").and_then(|t| t.trim().parse::<u32>().ok()) else {',
                 'let Some(pid) = ziel.strip_prefix("pid:").or(Some(ziel)).and_then(|t| t.trim().parse::<u32>().ok()) else {',
                 "nackte Zahl wurde angenommen", ziel)

        # G4: Fortsetzen (-CONT) geht ohne Freigabe durch. Allein diese
        # Mutation -- G1 macht schon beide Faelle rot, deshalb wird sie
        # getrennt gestellt (sonst misst sie nicht den -CONT-Waechter).
        mutation("-CONT-ohne-freigabe",
                 '                Ok(_) => return antwort_fehler("nicht_freigegeben",\n'
                 '                    "prozess_pausieren ist fuer dieses Ziel nicht freigegeben -- es wird nichts getan."),',
                 '                Ok(_) if fortsetzen => {}\n'
                 '                Ok(_) => return antwort_fehler("nicht_freigegeben",\n'
                 '                    "prozess_pausieren ist fuer dieses Ziel nicht freigegeben -- es wird nichts getan."),',
                 "-CONT ging ohne Freigabe durch", ziel)
    finally:
        shutil.rmtree(ziel, ignore_errors=True)

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
