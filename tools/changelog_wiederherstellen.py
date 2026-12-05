"""Fehlende Changelog-Blöcke aus dem Git-Verlauf zurückholen.

Quelle: die drei Commits mit großem Netto-Verlust (d419f2a, bb7da12, 398f5fd).
Ein Block gilt als fehlend, wenn keines seiner markanten Titelwörter mehr im
heutigen Changelog steht. Eingefügt wird am Ende des gleichnamigen Abschnitts
(dort stehen die ältesten Einträge, die Reihenfolge bleibt chronologisch).
"""
import re
import subprocess
import sys

ROOT = "/root/chimera-git"
DATEI = f"{ROOT}/CHANGELOG.md"
ABSCHNITTE = ["Hinzugefügt", "Geändert", "Veraltet", "Entfernt", "Behoben",
              "Sicherheit", "Bekannte Einschränkungen", "Geprüft"]
QUELLEN = ["d419f2a^", "bb7da12^", "398f5fd^"]
AUSLASSEN = ("kapsel", "chimera-neustart")


def git(*a):
    return subprocess.run(["git", "-C", ROOT] + list(a), capture_output=True,
                          text=True, check=True).stdout


def parse(text):
    out, akt = {}, None
    for zeile in text.splitlines():
        m = re.match(r"^### (.+)$", zeile)
        if m:
            akt = m.group(1).strip()
            out.setdefault(akt, [])
            continue
        if re.match(r"^## ", zeile):
            akt = None
            continue
        if akt is None:
            continue
        if zeile.startswith("- **"):
            out[akt].append([zeile])
        elif out[akt] and zeile.startswith("  "):
            out[akt][-1].append(zeile)
    return out


def titel(block):
    t = block[0][3:]
    i = t.find("**")
    return (t[:i] if i > 0 else t).strip()


def woerter(block):
    t = titel(block).lower()
    t = re.sub(r"`[^`]*`", " ", t)
    t = re.sub(r"[`*_„“\"'()\[\]:,.;!?—–-]", " ", t)
    return [w for w in t.split() if len(w) > 4]


def main(trocken=False):
    heute_text = open(DATEI, encoding="utf-8").read()
    heute_low = heute_text.lower()
    heute = parse(heute_text)

    bekannt = set()
    for blocks in heute.values():
        for b in blocks:
            bekannt.add(re.sub(r"\W+", "", titel(b).lower())[:50])

    neu = {a: [] for a in ABSCHNITTE}
    for q in QUELLEN:
        for abschnitt, blocks in parse(git("show", f"{q}:CHANGELOG.md")).items():
            if abschnitt not in ABSCHNITTE:
                continue
            for b in blocks:
                t = titel(b).lower()
                if any(a in t for a in AUSLASSEN):
                    continue
                k = re.sub(r"\W+", "", t)[:50]
                if k in bekannt:
                    continue
                w = woerter(b)
                if w and all(x in heute_low for x in w):
                    continue          # inhaltlich vorhanden, nur anders betitelt
                bekannt.add(k)
                neu[abschnitt].append(b)

    gesamt = sum(len(v) for v in neu.values())
    print(f"einzufügen: {gesamt} Blöcke")
    for a in ABSCHNITTE:
        if neu[a]:
            print(f"  {a}: {len(neu[a])}")
    if trocken:
        return

    out = []

    def einsetzen(abschnitt):
        blocks = neu.get(abschnitt) or []
        if not blocks:
            return
        if out and out[-1].strip() != "":
            out.append("")
        for b in blocks:
            out.extend(b)
        neu[abschnitt] = []

    zeilen = heute_text.splitlines()
    akt = None
    for z in zeilen:
        m = re.match(r"^### (.+)$", z)
        if m:
            einsetzen(akt)              # Rest des alten Abschnitts zuerst
            akt = m.group(1).strip()
            out.append(z)
            continue
        if z.startswith("## "):
            einsetzen(akt)
            akt = None
        out.append(z)
    einsetzen(akt)

    open(DATEI, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(f"geschrieben: {DATEI}  ({len(out)} Zeilen)")


if __name__ == "__main__":
    main(trocken="--trocken" in sys.argv)
