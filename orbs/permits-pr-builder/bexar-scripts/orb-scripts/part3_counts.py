import json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257; C4 = f"{H}/bexar-data/converted4/_work"
grp = set(pq.read_table(f"{H}/bexar-data/atlas/pi196/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
built = {b["pid"] for b in json.load(open(f"{C4}/sa-part3/build-report.json"))["built"]}
per = collections.defaultdict(lambda: [0, set()])
for l in open(f"{C4}/sa-part3/links.jsonl"):
    r = json.loads(l)
    if r["pid"] in built: per[r["basis"]][0] += 1; per[r["basis"]][1].add(r["pid"])
b2 = json.load(open(f"{C4}/buildsa-2a/build-report.json"))["built"]
per["buildsa-2a"] = [sum(len(x["permits"]) for x in b2), {x["pid"] for x in b2}]
allnew, tot = set(), 0
for k, (n, p) in sorted(per.items(), key=lambda x: -len(x[1][1] - grp)):
    print(f"| {k} | {n:,} | {len(p):,} | {len(p - grp):,} |"); allnew |= p - grp; tot += n
print("total permits", tot, "first-permit union", len(allnew), f"{len(allnew)/N*100:.2f}", "after", len(grp)+len(allnew), f"{(len(grp)+len(allnew))/N*100:.2f}")
