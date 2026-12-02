import gzip, json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); T = f"{H}/bexar-data/converted4/publish/pi-pr3/tables"
pi = pq.read_table(f"{T}/property_improvement/part-00000.parquet", columns=["permit_number","property_cid"]).to_pydict()
pc = pq.read_table(f"{T}/parcel/part-00000.parquet", columns=["parcel_identifier","property_cid"]).to_pydict()
cid2p = dict(zip(pc["property_cid"], pc["parcel_identifier"]))
num2p = collections.defaultdict(set)
for n, c in zip(pi["permit_number"], pi["property_cid"]): num2p[n].add(cid2p.get(c))
st = collections.Counter()
for r in map(json.loads, gzip.open(f"{H}/bexar-in/held-next-4/buildsa-2a-rules/links-opendata-xy.jsonl.gz","rt")):
    a = str(r["ap_number"]).strip()
    if a in num2p: st["same_property" if r["bcad_prop_id"] in num2p[a] else "other_property"] += 1
print(dict(st))
