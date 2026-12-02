"""Index the published Atlas seed records and County property records by BCAD Property ID.

Reads (read-only): published-seeds.jsonl (from merge/published_records.py seeds; CIDs checked
against Atlas) and the published county `property` table part. Writes one SQLite file the
conversion workers read concurrently:
  pub(id TEXT PRIMARY KEY, property_cid TEXT, parcel TEXT, address TEXT, property TEXT)
The property record is rebuilt with the published null rule (published_records.entity) and is
used ONLY as the validation stand-in for Tax Office records; it is never written to the output.

Usage: build_published_db.py <published-seeds.jsonl> <tables-dir> <schema-dir> <out.sqlite>
"""
import json, os, sqlite3, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vendor", "merge"))
import pyarrow.parquet as pq
from published_records import entity, required

seeds_path, tdir, sdir, out = sys.argv[1:5]
req = required(sdir)
seeds = {}
for line in open(seeds_path):
    s = json.loads(line)
    seeds[s["property_cid"]] = s
t = pq.read_table(os.path.join(tdir, "property.parquet"))
cols = t.column_names
data = [t.column(c).to_pylist() for c in cols]
pc = cols.index("property_cid")
tmp = out + ".tmp"
if os.path.exists(tmp):
    os.remove(tmp)
db = sqlite3.connect(tmp)
db.execute("CREATE TABLE pub(id TEXT PRIMARY KEY, property_cid TEXT, parcel TEXT, address TEXT, property TEXT)")
n = 0
rows = []
for i in range(t.num_rows):
    s = seeds.get(data[pc][i])
    if not s:
        continue
    prop = entity({c: data[j][i] for j, c in enumerate(cols)}, "property", req)
    rows.append((s["parcel_identifier"], s["property_cid"], json.dumps(s["parcel"]), json.dumps(s["address"]), json.dumps(prop)))
    n += 1
db.executemany("INSERT INTO pub VALUES (?,?,?,?,?)", rows)
db.commit()
db.close()
os.replace(tmp, out)
print(json.dumps({"seeds": len(seeds), "with_property": n}))
