import json, os, sys, collections, pyarrow.parquet as pq
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")); import addr_norm as A
H=os.path.expanduser("~"); W=f"{H}/bexar-data/converted3/_work/buildsa-permits"; P=f"{H}/bexar-data/atlas/pi188"
par = dict(zip(*(pq.read_table(f"{P}/parcel.parquet", columns=["property_cid","parcel_identifier"]).column(c).to_pylist() for c in ("property_cid","parcel_identifier"))))
t = pq.read_table(f"{P}/property_improvement.parquet", columns=["property_cid","permit_number"])
num2pid = collections.defaultdict(set)
for pc, n in zip(t.column(0).to_pylist(), t.column(1).to_pylist()): num2pid[n].add(par[pc])
situs = {}
for l in open(f"{H}/bexar-data/atlas/county2/situs.tsv"):
    k, z, pid, _ = l.rstrip("\n").split("\t"); situs[pid] = k
def suf(k):
    tk = A._tokens(k); i = A._suffix_at(tk); return A.SUFFIXES[tk[i]] if i is not None else None
c = collections.Counter()
rows = [json.loads(l) for l in open(f"{W}/dropped.jsonl")] + [json.loads(l) for l in open(f"{W}/links.jsonl")]
for r in rows:
    if r["permit_number"] not in num2pid or "basis" not in r: continue
    same = r["pid"] in num2pid[r["permit_number"]]
    g = ""
    if r["basis"] == "bare-street+zip":
        a, b = suf(r["key"]), suf(situs[r["pid"]])
        g = "both-suffix-differ" if a and b and a != b else "one-or-no-suffix"
    c[(r["basis"], g, "same" if same else "other")] += 1
for k in sorted(c): print(k, c[k])
