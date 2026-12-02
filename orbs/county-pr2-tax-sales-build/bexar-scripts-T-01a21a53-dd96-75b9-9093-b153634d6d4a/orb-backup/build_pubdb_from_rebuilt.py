"""Build ~/bexar-data/converted/_work/published.sqlite (the table runner/convert.py reads) from the rebuilt published
County properties (rebuild_published_county.py build output; every entity CID-checked against the published tables).

pub(id, property_cid, parcel, address, property): id = the seed parcel_identifier (BCAD Property ID).
Also writes pub-ids.json {property_cid: id} for the merge. Stops when an ID maps to several properties.
usage: build_pubdb_from_rebuilt.py <rebuilt/props> <out.sqlite> <pub-ids.json>
"""
import json, os, sqlite3, sys, zipfile

props, out, ids_out = sys.argv[1:4]
rows, ids, seen = [], {}, {}
for f in sorted(os.listdir(props)):
    if not f.endswith(".zip"):
        continue
    pc = f[:-4]
    with zipfile.ZipFile(os.path.join(props, f)) as z:
        parcel, address, prop = (json.loads(z.read(f"data/{n}.json")) for n in ("parcel", "address", "property"))
    rid = str(parcel["parcel_identifier"])
    if rid in seen:
        sys.exit(f"id {rid} names properties {seen[rid]} and {pc}")
    seen[rid] = pc
    ids[pc] = rid
    rows.append((rid, pc, json.dumps(parcel), json.dumps(address), json.dumps(prop)))
tmp = out + ".tmp"
if os.path.exists(tmp):
    os.remove(tmp)
db = sqlite3.connect(tmp)
db.execute("CREATE TABLE pub(id TEXT PRIMARY KEY, property_cid TEXT, parcel TEXT, address TEXT, property TEXT)")
db.executemany("INSERT INTO pub VALUES (?,?,?,?,?)", rows)
db.commit()
db.close()
os.replace(tmp, out)
json.dump(ids, open(ids_out, "w"))
print(json.dumps({"properties": len(rows)}))
