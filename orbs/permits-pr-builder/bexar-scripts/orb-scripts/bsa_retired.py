import os, collections, pyarrow.parquet as pq
H=os.path.expanduser("~"); T=f"{H}/bexar-data/converted2/publish/property_improvement/tables"; C=f"{H}/bexar-in/live/county2"
cp = pq.read_table(f"{C}/parcel.parquet", columns=["parcel_identifier","property_cid"]).to_pylist()
cpid = {r["parcel_identifier"] for r in cp}; cpc = {r["property_cid"] for r in cp}
pp = pq.read_table(f"{T}/parcel/part-00000.parquet", columns=["parcel_identifier","property_cid"]).to_pylist()
rel = pq.read_table(f"{T}/property_has_property_improvement/part-00000.parquet", columns=["property_cid"]).column("property_cid").to_pylist()
n = collections.Counter(rel)
st = collections.Counter()
for r in pp:
    k = ("pid_in_county" if r["parcel_identifier"] in cpid else "pid_retired", "pcid_same" if r["property_cid"] in cpc else "pcid_diff")
    st[k+("props",)] += 1; st[k+("permits",)] += n[r["property_cid"]]
for k,v in sorted(st.items()): print(k, v)
print("county parcels", len(cp))
pi = pq.read_table(f"{T}/property_improvement/part-00000.parquet").schema.names; print(pi)
old = pq.read_table(f"{H}/bexar-in/live/pi/property_improvement.parquet").schema.names; print(old)
