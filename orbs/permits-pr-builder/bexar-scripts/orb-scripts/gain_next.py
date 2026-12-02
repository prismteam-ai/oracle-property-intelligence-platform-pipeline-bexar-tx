import gzip, glob, json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257
grp = set(pq.read_table(f"{H}/bexar-data/atlas/pi196/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
nums = set(pq.read_table(f"{H}/bexar-data/atlas/pi196/property_improvement.parquet", columns=["permit_number"]).column(0).to_pylist())
cur = set(pq.read_table(f"{H}/bexar-in/live/county2/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
print("group properties", len(grp), f"{len(grp)/N*100:.2f}%")
per, allfirst, seen_ap = {}, set(), set()
b = json.load(open(f"{H}/bexar-data/converted4/_work/buildsa-2a/build-report.json"))["built"]
s = {x["pid"] for x in b}; per["buildsa-2a"] = (sum(len(x["permits"]) for x in b), len(s), len(s - grp)); allfirst |= s - grp
for f in sorted(glob.glob(f"{H}/bexar-in/held-next/*/*.jsonl.gz")):
    L = [json.loads(l) for l in gzip.open(f, "rt")]
    st = collections.Counter()
    ok = []
    for r in L:
        a = str(r["ap_number"]).strip()
        if a in nums: st["ap_in_group"] += 1; continue
        if a in seen_ap: st["ap_dup_across_files"] += 1; continue
        if r["bcad_prop_id"] not in cur: st["off_roll"] += 1; continue
        seen_ap.add(a); ok.append(r)
    p = {r["bcad_prop_id"] for r in ok}
    per[os.path.basename(f)] = (len(ok), len(p), len(p - grp), dict(st)); allfirst |= p - grp
for k, v in per.items(): print(k, v)
g = len(allfirst)
print("cumulative first-permit", g, f"+{g/N*100:.2f} points", "gate 7523", "PASS" if g >= 7523 else "FAIL", "| after", len(grp) + g, f"{(len(grp)+g)/N*100:.2f}%")
