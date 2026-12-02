"""NEW ... MERGE parcels (Oracle 2026-12-01 guard): list, guard counts, 20 random for hand reading."""
import json, os, random, re
import pyarrow.parquet as pq
H = os.path.expanduser("~")
cp = pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
legal = {str(p): str(l or "").upper() for p, l in zip(*cp.values())}
situs = {}
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); situs[p] = a.upper()
def nb(t, m): return bool(re.search(r"\bNEW\b[^|]{0,40}$", t[:m.start()]))
allnew, guard_ok = [], []
for p, l in legal.items():
    t = l + " | " + situs.get(p, "")
    ms = list(re.finditer(r"\bMERGE", t))
    if ms and all(nb(t, m) for m in ms):
        allnew.append(p)
        if not re.search(r"\bMERGED?\s+INTO\b|\bDELETED\b|\bKILL", t): guard_ok.append(p)
print("NEW...MERGE parcels", len(allnew), "pass guard", len(guard_ok))
r = random.Random(20261203)
for p in r.sample(guard_ok, 20): print(p, "|", legal[p][:170], "|", situs.get(p))
json.dump(guard_ok, open(f"{H}/bexar-in/next/bxcomat/new_merge_ok.json", "w"))
