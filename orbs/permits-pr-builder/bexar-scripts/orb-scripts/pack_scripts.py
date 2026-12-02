"""Package the Bexar code this orb wrote or changed (coordinator 2026-12-02) into a staging dir with MANIFEST.md.
usage: pack_scripts.py <staging dir>"""
import os, re, shutil, sys, ast, datetime as dt
H = os.path.expanduser("~"); OUT = sys.argv[1]; shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
OB = f"{H}/workspace/.amp/in/orb-backup"; CODE = f"{H}/code/oracle-bexar-convert"
BACKUP = re.compile(r"\.(pre-[\w-]+|orig|v1|v2|v2a|v2pre|v3)(\.\w+)?$|\.pre-|\.orig$")
CODE_EXT = (".py", ".sh", ".mjs", ".js")
sel = []  # (src, dest)
for f in sorted(os.listdir(OB)):
    p = f"{OB}/{f}"
    if os.path.isfile(p) and f.endswith(CODE_EXT) and not BACKUP.search(f): sel.append((p, f"orb-scripts/{f}"))
for f in sorted(os.listdir(f"{OB}/cosa-out")):
    if f.endswith(".py") or f == "README.md": sel.append((f"{OB}/cosa-out/{f}", f"orb-scripts/cosa-out/{f}"))
# converter tree: files changed on this orb after the input tar was unpacked (2026-11-26 ~12:05Z); no zips/fixtures
cut = dt.datetime(2026, 11, 26, 12, 5).timestamp()
for root, ds, fs in os.walk(CODE):
    ds[:] = [d for d in ds if d not in ("node_modules", "__pycache__", "fixtures", ".venv")]
    for f in fs:
        p = os.path.join(root, f)
        if f.startswith("._") or f.endswith((".zip", ".png", ".car")) or os.path.getmtime(p) < cut: continue
        sel.append((p, "oracle-bexar-convert/" + os.path.relpath(p, CODE)))
for f in ("bh_monthly.py", "bh_parse.py", "run_all.sh"):
    sel.append((f"{H}/bexar-in/next/gaps2/bh/scripts/{f}", f"balcones-heights/{f}"))
sel.append((f"{H}/bexar-in/next/converse/x/data/harvest.py", "converse-smartgov/harvest.py"))

def describe(p):
    s = open(p, errors="ignore").read(4000)
    d = None
    if p.endswith(".py"):
        try: d = ast.get_docstring(ast.parse(open(p, errors="ignore").read()))
        except Exception: pass
    if not d:
        m = re.search(r'^\s*(?:#(?!!)|//|/\*+)\s*(.+)$', s, re.M)
        d = m.group(1) if m else None
    if not d and p.endswith(".md"): d = (re.search(r"^#+\s*(.+)$", s, re.M) or [None, "documentation"])[1]
    d = " ".join((d or "helper script (no header comment)").split())
    return d[:220] + ("…" if len(d) > 220 else "")

GROUPS = [(r"ossf", "OSSF / property_improvement"), (r"helotes", "Helotes MGO / property_improvement"),
          (r"mgo|liveoak|olmos", "MGO cities / property_improvement"), (r"legal|shardB", "SA legacy legal relink / property_improvement"),
          (r"bxcomat|bx_|bx3b|stage_bx", "BxCoMAT relinks / property_improvement"), (r"cosa|agol", "COSA AGOL / property_improvement"),
          (r"bsa|buildsa", "BuildSA Accela / property_improvement"), (r"converse", "Converse SmartGov / property_improvement"),
          (r"bh_|balcones", "Balcones Heights / property_improvement"), (r"lv2124|lv_|leon", "Leon Valley / property_improvement"),
          (r"lytle", "Lytle CivicGov / property_improvement"), (r"unt", "UNT-SA / property_improvement"),
          (r"county|bcad|transforms/bcad|coverage", "county data group"), (r"permit_cov|p249_", "Permit sources report analysis"),
          (r"sweep|one_edit|suffix|unit|alias|nozip|tiger|t4_|precision|identity|orphan", "SA/BuildSA linking / property_improvement"),
          (r"upload|verify|readback|pin|car|kubo|dag|rootcheck|importcar|tables-list|fetch-part|cidv1|fb\.sh", "publish & Filebase / property_improvement"),
          (r"finalize|merge|rebuild|part\d|p6_|p7_|convert|sa-|sa_|gate|schemadiff|lex|hash", "SA legacy + build / property_improvement")]
def group(dst):
    for pat, g in GROUPS:
        if re.search(pat, dst, re.I): return g
    return "property_improvement"

lines = ["# Bexar scripts from orb thread T-01a21a84-14a0-7395-a057-3f6eebe9e7b0", "",
         "Code only (no data, receipts, outputs or secrets). Filebase credentials are read from ~/.config/bexar/filebase.env by fb.sh;",
         "GitHub tokens are never embedded. `oracle-bexar-convert/` holds converter files changed on this orb after the input tar;",
         "`orb-scripts/` holds this orb's own scripts (backup copies such as *.pre-*.py were left out). Kit scripts received from",
         "other threads unchanged (shard pull/analyze kits, sender BH/SWQ/Lytle tools) are not included.", "",
         "| path | what it does | source / data group |", "|---|---|---|"]
for src, dst in sel:
    assert os.path.getsize(src) < 1_000_000, src
    os.makedirs(os.path.dirname(f"{OUT}/{dst}"), exist_ok=True); shutil.copy2(src, f"{OUT}/{dst}")
    lines.append(f"| {dst} | {describe(src).replace('|', '/')} | {group(dst)} |")
open(f"{OUT}/MANIFEST.md", "w").write("\n".join(lines) + "\n")
print(len(sel), "files")
