import gzip, json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~")
L = [json.loads(l) for l in gzip.open(f"{H}/bexar-in/sa-legacy-c/links-c-nozip.jsonl.gz", "rt")]
assert {r["rule"] for r in L} == {"nozip-unique-county"}
pids = {r["bcad_prop_id"] for r in L}
print("rows", len(L), "unique ap", len({r["ap_number"] for r in L}), "pids", len(pids))
pi188 = set(pq.read_table(f"{H}/bexar-data/atlas/pi188/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
cur = set(pq.read_table(f"{H}/bexar-in/live/county2/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
pub = pq.read_table(f"{H}/bexar-data/atlas/pending-pi/property_improvement.parquet", columns=["permit_number"]).column(0).to_pylist()
pubset = set(pub)
kept = set(l.strip() for l in open(f"{H}/bexar-data/converted/_work/sa-permits/dedupe/kept_ap_numbers.txt"))
no_perm = pids - pi188
print("pids with no permit in #188:", len(no_perm), "| of those in current County group:", len(no_perm & cur))
print("pids not in current County group:", len(pids - cur), "permits on them:", sum(1 for r in L if r["bcad_prop_id"] not in cur))
print("ap not in kept_ap_numbers:", sum(1 for r in L if r["ap_number"] not in kept), "ap already in pending group:", sum(1 for r in L if r["ap_number"] in pubset))
bsa = json.load(open(f"{H}/bexar-data/converted3/_work/buildsa-permits/build-report.json"))["built"]
sg = json.load(open(f"{H}/bexar-data/converted3/_work/city-permits-sg20/build-report.json"))["built"]
part1_new = ({b["pid"] for b in bsa} | {b["pid"] for b in sg}) - pi188
c_new = (no_perm & cur)
gain = len(part1_new | c_new)
print("BuildSA+SmartGov first-permit", len(part1_new), "| rule (c) first-permit (current group)", len(c_new), "| overlap", len(part1_new & c_new), "| cumulative", gain)
print("gross (without current-group filter):", len(part1_new | no_perm))
for n in (gain, len(part1_new | no_perm)): print(n, f"{n/752257*100:.3f} points")
