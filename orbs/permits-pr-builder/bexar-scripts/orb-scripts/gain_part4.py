import gzip, glob, json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257; T = f"{H}/bexar-data/converted4/publish/pi-pr3/tables"
grp = set(pq.read_table(f"{T}/parcel/part-00000.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
nums = set(pq.read_table(f"{T}/property_improvement/part-00000.parquet", columns=["permit_number"]).column(0).to_pylist())
cur = set(pq.read_table(f"{H}/bexar-in/live/county4/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
unl = {json.loads(l)["permit_number"] for l in open(f"{H}/bexar-data/converted4/_work/buildsa-2a/unlinked.jsonl")}
allf, seen = set(), set()
for f in sorted(glob.glob(f"{H}/bexar-in/held-next-4/buildsa-2a-rules/*.jsonl.gz")):
    st = collections.Counter(); ok = []
    for r in map(json.loads, gzip.open(f, "rt")):
        a = str(r["ap_number"]).strip()
        if a not in unl: st["not_in_2a_unlinked"] += 1
        if a in nums: st["ap_in_group"] += 1; continue
        if a in seen: st["dup_across_files"] += 1; continue
        if r["bcad_prop_id"] not in cur: st["off_roll"] += 1; continue
        seen.add(a); ok.append(r)
    p = {r["bcad_prop_id"] for r in ok}
    print(os.path.basename(f), len(ok), "permits", len(p), "properties", len(p - grp), "first-permit", dict(st)); allf |= p - grp
g = len(allf); print("group", len(grp), f"{len(grp)/N*100:.2f}%", "| part 4 first-permit", g, f"+{g/N*100:.2f} points", "PASS" if g >= 7523 else "FAIL", "| after", len(grp)+g, f"{(len(grp)+g)/N*100:.2f}%")
