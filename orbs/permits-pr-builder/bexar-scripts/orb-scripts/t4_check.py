"""Test-4 in-city SA legacy matches: status against #214 and the current sa-permits linker (norm+bare)."""
import csv, json, os, sys, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import situs_link
R = list(csv.DictReader(open(f"{H}/bexar-in/next/t4/in/inside_city_vs_sa_unlinked.csv")))
t = pq.read_table(f"{H}/bexar-data/atlas/pi214/property_improvement.parquet", columns=["permit_number", "property_cid"])
pub = collections.defaultdict(set)
for n, c in zip(t.column(0).to_pylist(), t.column(1).to_pylist()):
    if n: pub[str(n)].add(c)
par = pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["property_cid", "parcel_identifier"])
c2p = dict(zip(par.column(0).to_pylist(), map(str, par.column(1).to_pylist())))
idx = situs_link.SitusIndex(f"{H}/bexar-data/atlas/county7/situs.tsv", "norm+bare")
st = collections.Counter(); out = []
for r in R:
    n = r["permit_number"]
    if n in pub:
        on = {c2p.get(c) for c in pub[n]}
        st["published:" + ("same_pid" if r["pid"] in on else "other_pid")] += 1; continue
    cands, basis, reason = idx.link(r["street_key_raw"], r["uzip"], True)
    k = "now_links:" + ("same_pid" if reason is None and cands[0] == r["pid"] else "other" if reason is None else reason)
    st[k] += 1; out.append({**r, "now": k, "cands": cands, "basis": basis})
print(dict(st))
json.dump(out, open(f"{H}/bexar-in/next/t4/check.json", "w"), indent=0)
