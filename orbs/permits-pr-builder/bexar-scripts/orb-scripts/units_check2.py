"""Check 2: every published-copy record on a unit property in the final group is byte-identical (canonical JSON and
CID, merge_pi.cid) to the same permit's record on its #214 property in the same group; and what the source
properties are (legal description / property_type). usage: units_check2.py <staged-work> <final-group> <pi214-index>"""
import collections, json, os, re, sys, zipfile
import pyarrow.parquet as pq
H = os.path.expanduser("~")
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/publish")
os.environ.setdefault("BEXAR_SCHEMA_CACHE", f"{H}/bexar-data/converted/_work/schema-cache-latest")
import merge_pi  # noqa
WORK, G, IDX = sys.argv[1:4]
c2p = dict(zip(*pq.read_table(f"{H}/bexar-data/atlas/pi214/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict().values()))
c2p = {k: str(v) for k, v in c2p.items()}
copies = []
for f in os.listdir(f"{WORK}/prepared"):
    for r in json.loads(zipfile.ZipFile(f"{WORK}/prepared/{f}").read("captures/permits.json")):
        if r["source"] == "published-copy":
            copies.append((f[:-4], r["permit_number"], c2p[r["fields"]["published_property_cid"]]))
zips = {}
for x in map(json.loads, open(IDX)): zips.setdefault(str(x["parcel_identifier"]), []).append(x["property_cid"] + ".zip")
for f in os.listdir(G):
    if f.startswith("n-"):
        p = json.loads(zipfile.ZipFile(f"{G}/{f}").read("data/parcel.json"))["parcel_identifier"]
        zips.setdefault(str(p), []).append(f)
cache = {}
def recs(pid):
    if pid not in cache:
        cache[pid] = collections.defaultdict(list)
        for z in zips[pid]:  # a parcel id can have two properties (seed differs); records of all of them
            for r in merge_pi.permits_of(merge_pi.read_prop(f"{G}/{z}")): cache[pid][str(r.get("permit_number"))].append(r)
    return cache[pid]
st = collections.Counter(); bad = []
for unit, n, src in copies:
    a, b = recs(unit).get(str(n), []), recs(src).get(str(n), [])
    if len(a) != 1 or len(b) != 1: st[f"not_one_each:{len(a)}:{len(b)}"] += 1; bad.append((unit, n, src)); continue
    same = merge_pi.cid(a[0]) == merge_pi.cid(b[0]) and json.dumps(a[0], sort_keys=True) == json.dumps(b[0], sort_keys=True)
    st["identical" if same else "different"] += 1
    if not same and len(bad) < 10: bad.append((unit, n, src, merge_pi.cid(a[0]), merge_pi.cid(b[0])))
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text", "property_type"]).to_pydict()
info = {p: (l or "", t) for p, l, t in zip(*cp.values())}
CONDO = re.compile(r"CONDO|TOWNHOME|TOWNHOUSE|TOWN HOME|TWNHM|\bTH\b|\bUNIT\b|COMMON|\bAPTS?\b|APARTMENT|VILLAS?\b|LOFTS?\b|\bPUD\b|REGIME|DECLARATION")
srcs = sorted({s for _, _, s in copies}); cls = collections.Counter(); other = []
for s in srcs:
    l, t = info.get(s, ("", None))
    k = "legal_condo_townhouse" if CONDO.search(l.upper()) else f"type:{t}"
    cls[k] += 1
    if k != "legal_condo_townhouse": other.append((s, t, l[:110], sum(1 for c in copies if c[2] == s)))
print(json.dumps({"multi_property_parcels_touched": sum(len(zips[p]) > 1 for p in cache), "copies": len(copies), "unit_properties": len({u for u, _, _ in copies}), "check": dict(st), "bad": bad,
                  "source_properties": len(srcs), "source_class": dict(cls)}, indent=1))
for o in sorted(other, key=lambda x: -x[3]): print("NOT-CONDO-BY-LEGAL", o)
