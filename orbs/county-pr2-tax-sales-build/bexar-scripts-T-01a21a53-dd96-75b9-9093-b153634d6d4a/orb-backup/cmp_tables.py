"""Compare a merged export dir with a single export-tables dir: per table schema (names, types, kv metadata except
nothing), total rows, per-part rows (part boundaries), and rows in the same order (full table equality)."""
import glob, json, os, sys
import pyarrow as pa, pyarrow.parquet as pq
A, B = sys.argv[1], sys.argv[2]
names = sorted(n for n in os.listdir(A) if os.path.isdir(os.path.join(A, n)))
assert names == sorted(n for n in os.listdir(B) if os.path.isdir(os.path.join(B, n))), "table sets differ"
bad = []
for n in names:
    fa, fb = sorted(glob.glob(f"{A}/{n}/*.parquet")), sorted(glob.glob(f"{B}/{n}/*.parquet"))
    ra = [pq.ParquetFile(f).metadata.num_rows for f in fa]; rb = [pq.ParquetFile(f).metadata.num_rows for f in fb]
    ma = [pq.ParquetFile(f).metadata.metadata for f in fa]; mb = [pq.ParquetFile(f).metadata.metadata for f in fb]
    sa = pq.ParquetFile(fa[0]).schema; sb = pq.ParquetFile(fb[0]).schema
    ta = pa.concat_tables([pq.read_table(f) for f in fa]).replace_schema_metadata(None)
    tb = pa.concat_tables([pq.read_table(f) for f in fb]).replace_schema_metadata(None)
    ok = {"parquet_schema": sa.equals(sb), "kv": ma == mb, "part_rows": ra == rb, "rows_in_order": ta.equals(tb)}
    if not all(ok.values()): bad.append((n, ok, ra, rb))
print(json.dumps({"tables": len(names), "bad": bad}, default=str))
