import os, collections, pyarrow.parquet as pq
H=os.path.expanduser("~"); T=f"{H}/bexar-data/converted2/publish/property_improvement/tables"
new = set(pq.read_table(f"{H}/bexar-in/live/county2/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
oldc = set(pq.read_table(f"{H}/bexar-in/live/county/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
par = {r["property_cid"]: r["parcel_identifier"] for r in pq.read_table(f"{T}/parcel/part-00000.parquet", columns=["parcel_identifier","property_cid"]).to_pylist()}
pi = pq.read_table(f"{T}/property_improvement/part-00000.parquet", columns=["property_cid","permit_number","improvement_type"]).to_pylist()
ret = [r for r in pi if par[r["property_cid"]] not in new]
print("retired rows", len(ret), "distinct numbers", len({r["permit_number"] for r in ret}), "distinct (prop,number)", len({(r["property_cid"], r["permit_number"]) for r in ret}))
print("retired pids also missing from old county", sum(1 for pc in {r['property_cid'] for r in ret} if par[pc] not in oldc), "of", len({r['property_cid'] for r in ret}))
print("old county parcels", len(oldc), "new", len(new), "new-only", len(new-oldc), "old-only", len(oldc-new))
print(collections.Counter(r["improvement_type"] for r in ret).most_common(6))
