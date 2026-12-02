import json, os, collections, random, pyarrow.parquet as pq
H=os.path.expanduser("~"); W=f"{H}/bexar-data/converted3/_work/buildsa-permits"; P=f"{H}/bexar-data/atlas/pi188"
par = dict(zip(*(pq.read_table(f"{P}/parcel.parquet", columns=["property_cid","parcel_identifier"]).column(c).to_pylist() for c in ("property_cid","parcel_identifier"))))
t = pq.read_table(f"{P}/property_improvement.parquet", columns=["property_cid","permit_number"])
num2pid = collections.defaultdict(set)
for pc, n in zip(t.column(0).to_pylist(), t.column(1).to_pylist()): num2pid[n].add(par[pc])
situs = {}
for l in open(f"{H}/bexar-data/atlas/county2/situs.tsv"):
    k, z, pid, _ = l.rstrip("\n").split("\t"); situs[pid] = (k, z)
L = [json.loads(l) for l in open(f"{W}/links.jsonl")]
o = [r for r in L if r["permit_number"] in num2pid]
print(len(o), collections.Counter(r["basis"] for r in o))
random.seed(3)
for r in random.sample(o, 12): print(r["permit_number"], (r["key"], r["zip"]), "->", r["pid"], situs.get(r["pid"]), "| published on", [(p, situs.get(p)) for p in num2pid[r["permit_number"]]][:2])
