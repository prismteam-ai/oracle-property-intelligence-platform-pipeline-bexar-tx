"""Build ~/bexar-data/converted/_work/levy.sqlite from the laptop's levy.jsonl.gz (lines {id, source_http_request, page,
page_sha256, levy_text}). Stops on a repeated id or a line missing a field.
usage: build_levydb.py <levy.jsonl.gz>
"""
import gzip, json, os, sqlite3, sys

out = os.path.expanduser("~/bexar-data/converted/_work/levy.sqlite")
tmp = out + ".tmp"
if os.path.exists(tmp):
    os.remove(tmp)
db = sqlite3.connect(tmp)
db.execute("CREATE TABLE levy(id TEXT PRIMARY KEY, source_http_request TEXT, page TEXT, page_sha256 TEXT, levy_text TEXT)")
n = 0
with gzip.open(sys.argv[1], "rt") as f:
    rows = []
    for l in f:
        d = json.loads(l)
        rows.append((str(d["id"]), json.dumps(d["source_http_request"]), d["page"], d["page_sha256"], d["levy_text"]))
        if len(rows) == 50000:
            db.executemany("INSERT INTO levy VALUES (?,?,?,?,?)", rows); n += len(rows); rows = []
    db.executemany("INSERT INTO levy VALUES (?,?,?,?,?)", rows); n += len(rows)
db.commit()
db.close()
os.replace(tmp, out)
print(json.dumps({"accounts": n}))
