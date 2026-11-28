"""Gegenprobe zu test_prozess_beenden.py (Regel 9).

Drei Zusagen von `beenden` werden einzeln aus dem Quelltext entfernt, neu
gebaut und der Test darauf angesetzt -- er muss an der erwarteten Stelle rot
werden. Bleibt eine Mutation gruen, prueft der Test sie nicht.

Verfaelscht wird `rust/crates/sohelper/src/main.rs`; gebaut wird in ein eigenes
Zielverzeichnis (`CARGO_TARGET_DIR`), damit das gute Binary liegen bleibt. Die
Quelle wird **immer** zurueckgeschrieben (try/finally).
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
TEST = ROOT / "tests" / "test_prozess_beenden.py"
CARGO = os.environ.get("CARGO") or str(Path.home() / ".cargo" / "bin" / "cargo")
if not Path(CARGO).is_file():
    CARGO = shutil.which("cargo") or CARGO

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
        timeout=1800,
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
        bad(f"{name}: verfaelschte Fassung baut nicht")
        return
    rc, aus = lauf(b)
    if rc == 0:
        bad(f"{name}: Test blieb gruen")
    elif erwartete_zeile in aus:
        ok(f"{name}: rot bei '{erwartete_zeile}'")
    else:
        bad(f"{name}: rot, aber nicht an der erwarteten Stelle")
        for zeile in aus.splitlines():
            if "FAIL" in zeile:
                print("       ", zeile.strip())
                break


def main() -> int:
    print("=== Gegenprobe: beenden muss fragen, schonen und eskalieren ===")
    if not Path(CARGO).is_file():
        print(f"  uebersprungen: kein cargo ({CARGO})")
        return 0

    rc, aus = lauf(None)
    if rc == 0:
        ok("unveraendert gruen")
    else:
        bad("unveraendert schon rot -- Gegenprobe nicht aussagekraeftig")
        for zeile in aus.splitlines():
            if "FAIL" in zeile:
                print("       ", zeile.strip())
        return 1

    ziel = Path(tempfile.mkdtemp(prefix="sohelper-beenden-gp-"))
    try:
        # G1: Die Freigabe wird nicht mehr beachtet -- beenden ohne Erlaubnis.
        mutation(
            "ohne-freigabe",
            '''                Ok(a) if a.get("erlaubt").and_then(Value::as_bool) == Some(true) => {}
                Ok(_) => return antwort_fehler("nicht_freigegeben",
                    "prozess_beenden ist fuer dieses Ziel nicht freigegeben -- es wird nichts getan."),''',
            '''                Ok(_) => {}''',
            "Ablehnung nicht erkannt", ziel,
        )

        # G2: Die Ausnahmen fallen weg -- Chimera duerfte sich selbst beenden.
        mutation(
            "ohne-ausnahmen",
            '''            if let Err(grund) = chimera_wacht_pruefen(pid, &name) {
                return antwort_fehler("ausgenommen", &grund);
            }
            // Frist: Vorgabe 5 s''',
            '''            // Frist: Vorgabe 5 s''',
            "nicht abgelehnt", ziel,
        )

        # G3: Kein SIGTERM mehr -- sofort SIGKILL ist "kill -9 auf Verdacht",
        # genau das, was die Regel verbietet. Der Test misst die Frist.
        mutation(
            "sofort-sigkill",
            '''            let _ = std::process::Command::new("kill").arg("-TERM").arg(pid.to_string()).status();''',
            '''            let _ = std::process::Command::new("kill").arg("-KILL").arg(pid.to_string()).status();''',
            "zu schnell fuer eine Frist", ziel,
        )
    finally:
        shutil.rmtree(ziel, ignore_errors=True)

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
