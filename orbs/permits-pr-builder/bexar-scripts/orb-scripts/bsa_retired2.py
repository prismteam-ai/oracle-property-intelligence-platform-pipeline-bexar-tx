import os, collections, pyarrow.parquet as pq
H=os.path.expanduser("~"); T=f"{H}/bexar-data/converted2/publish/property_improvement/tables"; C=f"{H}/bexar-in/live/county2"; O=f"{H}/bexar-in/live/pi"
cpid = set(pq.read_table(f"{C}/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
for name, d, sub in (("#188", T, "/part-00000"), ("published-before-188", O, "")):
    def p(t): return f"{d}/{t}{sub}.parquet" if sub else f"{d}/{t}.parquet"
    par = {r["property_cid"]: r["parcel_identifier"] for r in pq.read_table(p("parcel"), columns=["parcel_identifier","property_cid"]).to_pylist()}
    pi = pq.read_table(p("property_improvement"), columns=["property_cid","source_http_request"]).to_pylist()
    st = collections.Counter()
    for r in pi:
        ret = par[r["property_cid"]] not in cpid
        host = (r["source_http_request"] or {}).get("url","")[:40] if isinstance(r["source_http_request"], dict) else str(r["source_http_request"])[:60]
        st[("retired" if ret else "ok")] += 1
        if ret: st[("retired_src", host.split("/")[2] if "//" in host else host)] += 1
    print(name, len(pi), sorted(st.items(), key=lambda x: -x[1])[:8])
