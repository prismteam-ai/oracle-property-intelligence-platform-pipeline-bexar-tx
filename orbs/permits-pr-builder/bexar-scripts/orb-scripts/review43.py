"""Review the 43 published-permit conflicts: per (published pid, other pid) group, printed address, county7 situs/legal of both,
BxCoMAT points, whether each pid is in county7, and the linker basis."""
import collections, glob, json, os
import pyarrow.parquet as pq
H = os.path.expanduser("~")
xs = [json.loads(l) for l in open(f"{H}/bexar-in/next/xmethod-after/cross_method_conflicts.jsonl")]
pr = {}
for f in (f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl", f"{H}/bexar-data/converted/_work/sa-permits/unlinked.jsonl"):
    for r in map(json.loads, open(f)): pr[r["permit_number"]] = (r.get("key"), r.get("zip"), r.get("basis") or r.get("reason"))
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text", "property_type"]).to_pydict()
L = {str(p): (l, t) for p, l, t in zip(*cp.values())}
S = collections.defaultdict(list)
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); S[p].append(f"{a}|{z}")
want = {p for x in xs for p in x["parcels"]}
bx = collections.defaultdict(set)
for f in glob.glob(f"{H}/bexar-in/next/bxcomat/raw/pages/*.json"):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]; p = (a.get("PropID") or "").split(".")[0]
        if p in want: bx[p].add(f"{a.get('Address')}|{a.get('ZIPCode')}")
g = collections.defaultdict(list)
for x in xs:
    if x["ns"] != "sa" or not x["published_236"]: continue
    pub = next(p for p, m in x["parcels"].items() if "published_236" in m); oth = [p for p in x["parcels"] if p != pub][0]
    g[(pub, oth, "+".join(sorted({m.split(":")[0] for m in x["parcels"][oth]})))].append(x["permit"])
for (pub, oth, m), ns in g.items():
    print(f"\n## {len(ns)} permits pub {pub} vs {m} {oth} | printed {sorted({pr.get(n, ('?',))[0:3] for n in ns})}")
    for p in (pub, oth):
        print(f"  {p} county7={'y' if p in L else 'N'} situs={S.get(p)} bx={sorted(bx.get(p, []))[:5]} legal={(L.get(p, ('',''))[0] or '')[:110]}")
