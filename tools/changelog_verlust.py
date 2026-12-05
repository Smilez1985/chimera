import subprocess, re, json, sys

ROOT = "/root/chimera-git"

def git(*a):
    return subprocess.run(["git", "-C", ROOT] + list(a), capture_output=True, text=True, check=True).stdout

COMMITS = ["d419f2a", "398f5fd", "bb7da12", "52a00a5", "506" ]

# alle Commits, die CHANGELOG.md gelöscht haben (mehr als 15 Zeilen ohne +)
log = git("log", "--format=%h", "--", "CHANGELOG.md").split()
lader = []
for c in log:
    d = git("show", c, "--", "CHANGELOG.md")
    minus = [l for l in d.splitlines() if l.startswith("-") and not l.startswith("---")]
    plus = [l for l in d.splitlines() if l.startswith("+") and not l.startswith("+++")]
    if len(minus) - len(plus) > 15:
        lader.append((c, len(minus), len(plus)))

print("Commits mit Netto-Verlust:")
for c, m, p in lader:
    print(f"  {c}  -{m} +{p}  {git('log','-1','--format=%ci %s',c).strip()[:90]}")
