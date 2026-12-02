"""Partial SA legal relink (4,230 jobs): drop permits already in #236 or staged in part 7; first permits net of #236, part 7, held;
county7 presence; 20 random first-permit links for the hand check (seed 188, as analyze.py)."""
import collections, gzip, json, os, random, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); D = f"{H}/bexar-in/next/legal-relink-partial/run"; W = f"{H}/bexar-data/converted10/_work"
links = [json.loads(l) for l in gzip.open(f"{D}/stage/links-sa-legacy-legal.jsonl.gz", "rt")]
pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in pi.column_names for x in pi.column(c).to_pylist() if x}
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
staged = {json.loads(l)["ap_number"]: json.loads(l)["bcad_prop_id"] for l in open(f"{W}/bx7/links-part7-sa-all.jsonl")}
XC = {c["permit"] for c in map(json.loads, open(f"{H}/bexar-in/next/xmethod/cross_method_conflicts.jsonl")) if c["ns"] == "sa"}  # any SA conflict
CS = f"{H}/workspace/.amp/in/orb-backup/cosa-share"
p7 = set(open(f"{CS}/part7_first_permit_props.txt").read().split()) | set(open(f"{W}/bx7/first_permit_net.txt").read().split())
held = set(open(f"{CS}/held_first_permit_props.txt").read().split())
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text", "property_usage_type", "property_type"]).to_pydict()
C = {str(p): (l, u, t) for p, l, u, t in zip(*cp.values())}
situs = {}
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); situs[p] = (a, z)
c = collections.Counter(); keep = []; conflict = []
for x in links:
    n, p = x["ap_number"], x["bcad_prop_id"]
    if n in XC: c["cross_method_conflict"] += 1; continue
    if n in pub: c["already_published_236"] += 1; continue
    if n in staged:
        c["already_staged_part7"] += 1
        if staged[n] != p: conflict.append((n, staged[n], p))
        continue
    if p not in C: c["pid_not_in_county7"] += 1; continue
    keep.append(x)
c["kept_permits"] = len(keep)
props = {x["bcad_prop_id"] for x in keep}
fp = {p for p in props if p not in grp}; net = fp - p7 - held
res = {"counts": dict(c), "properties": len(props), "first_vs_236": len(fp), "net_first_after_p7_held": len(net),
       "in_p7": len(fp & p7), "in_held": len(fp & held - p7), "staged_conflicts": len(conflict), "conflict_examples": conflict[:10]}
print(json.dumps(res, indent=1))
os.makedirs(f"{D}/p7", exist_ok=True)
with open(f"{D}/p7/links-legal-partial.jsonl", "w") as f:
    for x in keep: f.write(json.dumps({"ap_number": x["ap_number"], "bcad_prop_id": x["bcad_prop_id"], "rule": "sa-legacy-legal-ncb-blk-lot",
                                       "legal": x["legal"], "key": x["key"], "permit_address": x["permit_address"], "bcad_situs": x["bcad_situs"],
                                       "probe_ap": x["probe_ap"], "first_net": x["bcad_prop_id"] in net}) + "\n")
open(f"{D}/p7/first_permit_net.txt", "w").write("\n".join(sorted(net, key=int)) + "\n")
json.dump(res, open(f"{D}/p7/summary.json", "w"), indent=1)
seen = set(); uniq = [x for x in keep if x["bcad_prop_id"] in net and not (x["bcad_prop_id"] in seen or seen.add(x["bcad_prop_id"]))]
for i, x in enumerate(random.Random(188).sample(uniq, min(20, len(uniq))), 1):
    p = x["bcad_prop_id"]; l, u, t = C[p]
    print(i, x["ap_number"], "|", x["permit_address"], "| portal legal", x["legal"][:60], "->", p, "| situs", situs.get(p), "| county7 legal", (l or "")[:80], "|", u, t)
