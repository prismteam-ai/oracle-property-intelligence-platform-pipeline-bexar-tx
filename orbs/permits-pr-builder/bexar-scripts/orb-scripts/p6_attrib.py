"""Part 6 first-permit attribution: new properties (not in #214's group) per source/rule, unique to it, and net of held sets.
usage: p6_attrib.py <converted dir>"""
import collections, glob, json, os, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); C = sys.argv[1]
pub = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
allp = set()
for f in glob.glob(f"{C}/publish/pi-pr6/tables/parcel/*.parquet"):
    allp |= set(map(str, pq.read_table(f, columns=["parcel_identifier"]).column(0).to_pylist()))
new = allp - pub
src = collections.defaultdict(set)  # pid -> labels
for line in open(f"{C}/_work/staged-6/links.jsonl"):
    r = json.loads(line); lab = r["source"]
    if r["source"] == "mgo-connect": lab = "mgo:" + r["key"].split("-")[1]
    src[str(r["pid"])].add(lab)
for f, t in (("links-part6-sa.jsonl", "sa"), ("links-part6-buildsa.jsonl", "buildsa")):
    for line in open(f"{C}/_work/{f}"):
        r = json.loads(line); src[str(r["bcad_prop_id"])].add(f"{t}:{r['rule'].split(':')[0]}")
held = set()
for f in glob.glob(f"{H}/bexar-in/next/**/first_permit*.txt", recursive=True):
    if "mgo-olmospark" in f or "/t4/" in f: continue
    held |= {x.strip() for x in open(f) if x.strip()}
for f in [f"{H}/bexar-in/next/sa-relink/classB/classB_reroute_candidates.jsonl", f"{H}/bexar-in/next/cosa-bsb/bexar-candidate-cosa-bsb-orders.jsonl"]:
    for line in open(f):
        r = json.loads(line); held.add(str(r.get("bcad_prop_id") or r.get("parcel_identifier")))
held = held - pub - allp  # held sets not built into part 6
res = {"properties": len(allp), "new_vs_214": len(new), "coverage_pct": round(100 * len(allp) / 751360, 3),
       "new_without_source_label": len(new - set(src)), "held_not_in_part6": len(held)}
labs = sorted({l for v in src.values() for l in v})
for l in labs:
    s = {p for p in new if l in src[p]}
    res[l] = {"new": len(s), "only_this_source": len({p for p in s if src[p] == {l}})}
json.dump(res, open(f"{C}/attrib.json", "w"), indent=1); print(json.dumps(res, indent=1))
