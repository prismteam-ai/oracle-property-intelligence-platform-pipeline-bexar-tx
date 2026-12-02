"""Build local equivalents of the senders' linker bases, from county7 situs and the #249 tables.

- G/baseline/base.duckdb (Balcones Heights linker.py): situs(pid, addr, zip, from_cad=false), permitted(pid).
- /tmp/bexar/bx.duckdb + /tmp/bexar/atlas/c_property.parquet (Fair Oaks Ranch link_for.py): props(pid, addr, zip, in202, inp5);
  in202 = property already has a permit in #249, inp5 = false (part 5 is inside #249).
"permitted"/"covered" = BCAD pid whose property_cid appears in #249 property_has_property_improvement.
usage: gaps2_base.py <G dir>"""
import csv, os, sys
import duckdb, pyarrow as pa, pyarrow.parquet as pq

H = os.path.expanduser("~")
G = sys.argv[1]
A = f"{H}/bexar-data/atlas/county7"
T = f"{H}/bexar-data/converted11/publish/pi-pr7/tables"
os.makedirs(f"{G}/baseline", exist_ok=True)
os.makedirs("/tmp/bexar/atlas", exist_ok=True)

rows = [(r[2], r[0], r[1], r[3]) for r in csv.reader(open(f"{A}/situs.tsv"), delimiter="\t") if len(r) >= 4]
pcid = set(pq.read_table(f"{T}/property_has_property_improvement/part-00000.parquet", columns=["property_cid"]).column(0).to_pylist())
permitted = sorted({pid for pid, _, _, c in rows if c in pcid})
print("situs rows", len(rows), "#249 property_cids", len(pcid), "permitted pids", len(permitted))

for path in (f"{G}/baseline/base.duckdb", "/tmp/bexar/bx.duckdb"):
    if os.path.exists(path):
        os.remove(path)
con = duckdb.connect(f"{G}/baseline/base.duckdb")
ps = set(permitted)
S = pa.table({"pid": [r[0] for r in rows], "addr": [r[1] for r in rows], "zip": [r[2] for r in rows],
              "from_cad": [False] * len(rows), "in202": [r[0] in ps for r in rows], "inp5": [False] * len(rows)})
P = pa.table({"pid": permitted})
con.execute("create table situs as select pid, addr, zip, from_cad from S")
con.execute("create table permitted as select pid from P")
con.close()

con = duckdb.connect("/tmp/bexar/bx.duckdb")
con.execute("create table props as select pid, addr, zip, in202, inp5 from S")
con.close()
src = f"{A}/county_property.parquet"
dst = "/tmp/bexar/atlas/c_property.parquet"
if os.path.lexists(dst):
    os.remove(dst)
os.symlink(src, dst)
print("ok")
