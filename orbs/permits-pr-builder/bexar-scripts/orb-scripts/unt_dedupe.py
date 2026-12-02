"""UNT-SA links -> dedupe vs #236 (pi236 = #202/#214 + part 5 + part 6), part 7 staged, held first-permit lists.
usage: unt_dedupe.py <in-dir> <out-dir>"""
import collections, glob, json, os, sys
import pyarrow.parquet as pq
I, O = sys.argv[1:3]; H = os.path.expanduser("~"); N = f"{H}/bexar-in/next"
L = [json.loads(l) for l in open(f"{I}/unt_sa_links.jsonl")]
grp = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi236/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
g214 = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
t = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip().upper() for c in t.column_names for x in t.column(c).to_pylist() if x}
p7 = {json.loads(l)["bcad_prop_id"] for f in (f"{N}/mgo-leonvalley/sfx/links.jsonl", f"{N}/mgo-olmospark-redo/sfx/links.jsonl", f"{N}/lytle/out/links.jsonl")
      for l in open(f) if json.loads(l)["status_class"] == "issued"}
held = {}
for f in glob.glob(f"{N}/**/first_permit*.txt", recursive=True):
    if "/reg" in f or "unt-sa" in f: continue
    for p in open(f).read().split(): held.setdefault(p, set()).add(os.path.relpath(f, N))
st = collections.Counter(); keep = []; why_held = collections.Counter()
for x in L:
    p = str(x["pid"])
    if x["permit_number"].upper() in pub: st["drop:permit_number_in_236"] += 1; continue
    st["permits_kept"] += 1
    x = dict(x, in_214=p in g214, in_236=p in grp, in_part7=p in p7, in_held=sorted(held.get(p, ())))
    keep.append(x)
props = {x["pid"] for x in keep}
new = {x["pid"] for x in keep if not x["in_236"]}
new_net = {x["pid"] for x in keep if not x["in_236"] and not x["in_part7"] and not x["in_held"]}
for x in keep:
    if not x["in_236"] and x["pid"] not in new_net:
        for h in (x["in_held"] or ["part7"]): why_held[h.split("/")[0]] += 1
by_rule = collections.defaultdict(set)
for x in keep:
    if x["pid"] in new_net: by_rule[x["rule"]].add(x["pid"])
sm = {"links": len(L), **st, "properties": len(props), "props_already_in_214": len({x["pid"] for x in keep if x["in_214"]}),
      "props_already_in_236": len(props - new), "first_permit_vs_236": len(new), "first_permit_net_of_part7_and_held": len(new_net),
      "overlap_rows_by_set": dict(why_held), "net_props_by_rule": {k: len(v) for k, v in by_rule.items()},
      "permits_on_net_props": sum(x["pid"] in new_net for x in keep)}
os.makedirs(O, exist_ok=True); json.dump(sm, open(f"{O}/summary.json", "w"), indent=1); print(json.dumps(sm, indent=1))
with open(f"{O}/links_deduped.jsonl", "w") as f:
    for x in keep: f.write(json.dumps(x) + "\n")
open(f"{O}/first_permit_net.txt", "w").write("\n".join(sorted(new_net, key=int)) + "\n")
