"""Street-alias diagnostic (Atlas #247): 100 random SA legacy rows still unmatched after #236, part 7 (staged) and the
partial legal relink, with per-row evidence for hand classification. Analysis only.  usage: alias_diag_sample.py <out-dir>"""
import collections, difflib, json, os, random, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
C = f"{H}/code/oracle-bexar-convert/bexar-convert"
sys.path.insert(0, f"{C}/tracks/sa-permits/lib"); sys.path.insert(0, f"{C}/vendor/oracle-bexar/common")
sys.path.insert(0, f"{C}/vendor/oracle-bexar/sa-permits/scripts")
import addr_norm  # noqa: E402
from xlsx_rows import rows as xlsx_rows  # noqa: E402
W10 = f"{H}/bexar-data/converted10/_work"

pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in pi.column_names for x in pi.column(c).to_pylist() if x}
linked = set()
for f in (f"{W10}/bx7/links-part7-sa-all.jsonl", f"{W10}/bx7/links-bx-sa.jsonl",
          f"{H}/bexar-in/next/legal-relink-partial/run/p7/links-legal-partial.jsonl"):
    linked |= {json.loads(l)["ap_number"] for l in open(f)}
U, seen, c = [], set(), collections.Counter()
for l in open(f"{H}/bexar-data/converted/_work/sa-permits/unlinked.jsonl"):
    r = json.loads(l); n = r["permit_number"]
    if n in seen: continue
    seen.add(n)
    c[r["reason"]] += 1
    if n in pub: c["x_pub236"] += 1; continue
    if n in linked: c["x_part7_or_legal"] += 1; continue
    c["left:" + r["reason"]] += 1
    if r["reason"] == "unmatched" and r["key"]: U.append(r)
pop = {"counts": dict(c), "population_unmatched_with_key": len(U)}

# BCAD situs (county7): zip -> street -> numbers; street -> zips
zs = collections.defaultdict(lambda: collections.defaultdict(set)); sz = collections.defaultdict(set)
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    k, z, pid, _ = line.rstrip("\n").split("\t")
    t = addr_norm.norm(k).split()
    if len(t) < 2 or not t[0][0].isdigit(): continue
    st = " ".join(t[1:]); zs[z][st].add(t[0]); sz[st].add(z)

rng = random.Random(20261201247); S = rng.sample(U, 100)
need = collections.defaultdict(dict)
for r in S: need[r["source"]["file"]][r["source"]["xlsx_row"]] = r
raw = {}
for f, rows in need.items():
    it = list(xlsx_rows(f"{H}/bexar-data/sa-permits/raw/{f}")); hdr = it[0]
    for i, r in rows.items():
        v = it[i - 1]; raw[r["permit_number"]] = {h: (v[j] if j < len(v) and v[j] is not None else "") for j, h in enumerate(hdr)}
out = []
for r in S:
    t = addr_norm.norm(r["key"]).split(); z = r["zip"]
    num, st = (t[0], " ".join(t[1:])) if t and t[0][0].isdigit() else ("", " ".join(t))
    streets = zs.get(z, {})
    sim = difflib.get_close_matches(st, list(streets), n=3, cutoff=0.6)
    out.append({"permit": r["permit_number"], "key": r["key"], "zip": z, "num": num, "street": st,
                "street_in_zip": st in streets, "num_on_street_in_zip": num in streets.get(st, ()),
                "street_other_zips": sorted(sz.get(st, ()))[:6],
                "nums_on_street_in_zip": sorted(streets.get(st, ()), key=lambda x: (len(x), x))[:12],
                "similar_in_zip": [[s, num in streets[s]] for s in sim],
                "raw": {k: str(v) for k, v in raw.get(r["permit_number"], {}).items() if str(v).strip()}})
json.dump(pop, open(f"{OUT}/population.json", "w"), indent=1)
with open(f"{OUT}/sample100.jsonl", "w") as f:
    for x in out: f.write(json.dumps(x) + "\n")
print(json.dumps(pop, indent=1)); print("hdr", list(raw[S[0]["permit_number"]].keys()) if raw else None)
