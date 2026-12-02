"""Count dropped/held County properties that carry permits in the merged property_improvement group.
usage: pi_dropped.py <pi tables dir> <not-kept.json> <pub-ids.json>"""
import json, sys, collections
import pyarrow.parquet as pq
d, nk_path, ids_path = sys.argv[1:4]
for n in ("properties", "parcel", "property_has_property_improvement"):
    print(n, pq.ParquetFile(f"{d}/{n}.parquet").schema_arrow.names)
props = pq.read_table(f"{d}/properties.parquet", columns=["property_cid"]).column(0).to_pylist()
rel = collections.Counter(pq.read_table(f"{d}/property_has_property_improvement.parquet", columns=["property_cid"]).column(0).to_pylist())
par = pq.read_table(f"{d}/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pylist()
pid = {r["property_cid"]: r["parcel_identifier"] for r in par}
nk = json.load(open(nk_path))
pi = set(props)
out = {}
for k, v in nk.items():
    hit = [c for c in v if c in pi]
    out[k] = {"properties": len(v), "with_pi_property": len(hit), "with_permits": sum(1 for c in hit if rel[c]),
              "permits": sum(rel[c] for c in hit), "examples": [(pid.get(c), c) for c in hit if rel[c]][:10]}
print(json.dumps(out, indent=1))
