"""Published SA permits linked by the bare-street rule whose bare key is only a house number + directional (e.g. '1718 W SUMMIT' -> bare
'1718 W' -> '1718 WEST AVE'). For each, the right parcel = county7 situs equal to the printed number+street (any suffix), unique in the zip
or countywide; plus legal-relink agreement. Writes next/xmethod/bare_dir_fix.jsonl."""
import collections, gzip, json, os, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"); import addr_norm
D = {"N","S","E","W","NE","NW","SE","SW"}
t = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number"]).to_pydict(); pub = set(t["permit_number"])
idx = collections.defaultdict(set); zidx = collections.defaultdict(set); S = {}
def core(a):  # number + street words without suffix
    tk = addr_norm.norm(re.sub(r" SAN ANTONIO$", "", a.upper().strip())).split()
    return " ".join(tk[:1] + [w for w in tk[1:] if w not in addr_norm.C1.values()]) if hasattr(addr_norm, "C1") else " ".join(tk)
sys.path.insert(0, f"{H}/bexar-in/next/legal-relink-partial/run/scripts")
from addr import C1
SUF = set(C1.values()) | set(C1.keys())
def core(a):
    """number + street words; a trailing suffix is dropped only when a non-directional name word remains (the bug being fixed)."""
    tk = re.sub(r" SAN ANTONIO$", "", " ".join(a.upper().replace(".", "").split())).split()  # raw words: norm() turns a final SUMMIT into SMT
    while len(tk) > 2 and tk[-1] in SUF and any(w not in D for w in tk[1:-1]): tk = tk[:-1]
    return " ".join(tk)
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); k = core(a); idx[k].add(p); zidx[(k, z)].add(p); S[p] = (a, z)
leg = {x["ap_number"]: x["bcad_prop_id"] for x in map(json.loads, gzip.open(f"{H}/bexar-in/next/legal-relink-partial/run/stage/links-sa-legacy-legal.jsonl.gz", "rt"))}
out = []; c = collections.Counter()
for x in map(json.loads, open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl")):
    if x["basis"] != "bare-street+zip": continue
    tk = (addr_norm.bare(addr_norm.norm(x["key"])) or "").split()
    if not (len(tk) <= 2 and all(w in D for w in tk[1:])) or x["permit_number"] not in pub: continue
    k = core(x["key"]); cand = zidx.get((k, x["zip"])) or idx.get(k, set())
    right = next(iter(cand)) if len(cand) == 1 else None
    cls = "wrong_move" if right and right != x["pid"] else "ambiguous_remove"
    lg = leg.get(x["permit_number"])
    c[cls] += 1; c["legal_agrees" if lg and lg == right else "legal_differs" if lg else "no_legal"] += 1
    out.append({"permit_number": x["permit_number"], "printed": x["key"], "zip": x["zip"], "published_pid": x["pid"], "published_situs": S.get(x["pid"]),
                "right_pid": right, "right_situs": S.get(right), "candidates": sorted(cand), "legal_relink_pid": lg, "class": cls})
with open(f"{H}/bexar-in/next/xmethod/bare_dir_fix.jsonl", "w") as f:
    for r in out: f.write(json.dumps(r) + "\n")
print(dict(c)); print(collections.Counter((r["printed"].split(" ", 1)[1], r["published_situs"][0].split(" ", 1)[1] if r["published_situs"] else None, r["class"]) for r in out))
for r in out:
    if r["class"] != "wrong_move": print(r)
