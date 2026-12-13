"""Waechter: kein Bauaufruf ohne die Features, die die Cargo.toml verlangt.

WARUM (13.12.2026, gemessen): Seit 25f68f0 tragen `chimera-sohelper` und
`chimera-runner` `required-features` (Gewaltenteilung: drei Dienste, drei
Binaries). Ein `cargo build` ohne `--features` bricht dann ab -- oder,
schlimmer, er ueberspringt das Binary **still**, wenn er es nicht mit
`--bin` nennt. Genau daran war das Rust-Workflow sechs Stunden rot, ohne
dass es jemandem auffiel (beobachtet wurde nur `Tests`).

Der Test baut NICHTS und startet NICHTS. Er liest die Zusage aus den
Cargo.toml-Dateien und prueft die Bauaufrufe im Repo dagegen. Damit faellt
auch ein kuenftiges Binary mit `required-features` auf, ohne dass hier eine
Liste nachgezogen werden muss -- die Quelle ist die Cargo.toml, nicht
dieser Test.

  R01 Workflow-Aufrufe nennen die Features ihres Binaries
  R02 kein Build-Aufruf im Repo nennt ein Rollen-Binary ohne sein Feature
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUST = ROOT / "rust"

PASS = FAIL = 0


def ok(m):
    global PASS
    PASS += 1
    print(f"  ok    {m}")


def bad(m):
    global FAIL
    FAIL += 1
    print(f"  FAIL  {m}")


def bins_mit_features() -> dict[str, list[str]]:
    """{bin-name: [features]} aus allen Cargo.toml im Workspace."""
    ergebnis: dict[str, list[str]] = {}
    for toml in RUST.glob("crates/*/Cargo.toml"):
        text = toml.read_text(encoding="utf-8")
        for block in re.findall(r"\[\[bin\]\](.*?)(?=\n\[|\Z)", text, re.S):
            name = re.search(r'name\s*=\s*"([^"]+)"', block)
            feat = re.search(r"required-features\s*=\s*\[([^\]]*)\]", block)
            if name:
                ergebnis[name.group(1)] = (
                    re.findall(r'"([^"]+)"', feat.group(1)) if feat else []
                )
    return ergebnis


def bauzeilen() -> list[tuple[Path, int, str]]:
    """Zeilen im Repo, die `cargo build` und `--bin` nennen.

    Aufrufe ueber einen Zeilenumbruch werden zusammengezogen (Fortsetzung
    mit `\\`), damit `--bin` und `--features` als EIN Aufruf gelesen werden.
    """
    treffer = []
    for pfad in sorted(ROOT.rglob("*")):
        if not pfad.is_file() or pfad.suffix not in (".sh", ".yml", ".yaml", ".py", ".md"):
            continue
        if any(t in pfad.parts for t in ("target", ".git", "node_modules")):
            continue
        try:
            roh = pfad.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        text = re.sub(r"\\\n\s*", " ", roh)
        for nr, zeile in enumerate(text.splitlines(), 1):
            if "cargo build" in zeile and "--bin" in zeile and "cargo build" not in "#":
                treffer.append((pfad, nr, zeile.strip()))
            elif "cargo build" in zeile and "--bin" in zeile:
                treffer.append((pfad, nr, zeile.strip()))
    return treffer


def main() -> int:
    print("== Rust-Bau: Features, die die Rolle verlangt ==")
    soll = bins_mit_features()
    verletzt = False
    for pfad, nr, zeile in bauzeilen():
        for name, features in soll.items():
            if not features or f"--bin {name}" not in zeile:
                continue
            if pfad.suffix in (".yml", ".yaml"):
                if all(f in zeile for f in features):
                    ok(f"R01 {pfad.name}:{nr} baut {name} mit {features}")
                else:
                    verletzt = True
                    bad(f"R01 {pfad.name}:{nr} baut {name} ohne {features}")
            elif all(f in zeile for f in features):
                ok(f"R02 {pfad.relative_to(ROOT)}:{nr} baut {name} mit {features}")
            else:
                verletzt = True
                bad(f"R02 {pfad.relative_to(ROOT)}:{nr} baut {name} ohne {features}")

    if not verletzt:
        ok("kein Bauaufruf im Repo laesst die Features weg")

    print(f"\nErgebnis: {PASS} ok, {FAIL} fehlgeschlagen")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
