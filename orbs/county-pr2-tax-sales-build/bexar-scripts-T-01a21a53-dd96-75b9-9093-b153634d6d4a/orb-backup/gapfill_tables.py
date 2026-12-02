#!/usr/bin/env python3
"""Gap fill step 4: the new CountyTables parts. #197's parts stay as they are (their rows name the County schema CID in
data_group_cid, not a property's County root, so nothing in them changes); each table gets one appended part with the
rows the changed properties gained, and `properties` (property -> data-group roots) is rewritten whole with the new
County roots. Rows come from export-tables on the changed properties' CAR; a row is new when its key (cid or
relationship_cid, with property_cid) is not in #197's table for that property. Every #197 row of a changed property
must still be in the export (nothing dropped). Writes <out>/<table>/part-NNNNN.parquet and <out>/plan.json for
gapfill_tables_car.mjs.
usage: gapfill_tables.py <#197 tables dir> <#197 tables block json> <gap export dir> <new county root> <out>
"""
import glob, json, os, sys
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

old_dir, blk, gap_dir, root, out = sys.argv[1:6]
block = json.load(open(blk))
plan = {"county_root": root, "tables": {}}
for name, t in sorted(block["tables"].items()):
    files = sorted(glob.glob(f"{old_dir}/{name}/*.parquet"))
    assert [os.path.getsize(f) for f in files] == [p["bytes"] for p in t["parts"]], f"{name}: local parts differ from #197's"
    gfiles = sorted(glob.glob(f"{gap_dir}/{name}/*.parquet"))
    gap = pa.concat_tables([pq.read_table(f) for f in gfiles]) if gfiles else None
    schema = pq.ParquetFile(files[0]).schema_arrow
    md = dict(schema.metadata or {})
    md[b"elephant.county_root"] = root.encode()
    if name == "properties":
        # rewrite: same rows, the changed properties' County roots swapped
        old = pa.concat_tables([pq.read_table(f) for f in files])
        COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
        swap = dict(zip(gap["property_cid"].to_pylist(), gap[COUNTY].to_pylist()))
        col = [swap.get(p, c) for p, c in zip(old["property_cid"].to_pylist(), old[COUNTY].to_pylist())]
        assert sum(1 for p in old["property_cid"].to_pylist() if p in swap) == len(swap) == gap.num_rows
        tbl = old.set_column(old.column_names.index(COUNTY), COUNTY, pa.array(col, old.schema.field(COUNTY).type))
        md[b"elephant.part"] = b"0"
        os.makedirs(f"{out}/{name}", exist_ok=True)
        f = f"{out}/{name}/part-00000.parquet"
        pq.write_table(tbl.replace_schema_metadata(md), f, compression="zstd")
        plan["tables"][name] = {"replace": [f], "append": [], "rows": tbl.num_rows, "new_rows": 0}
        continue
    if gap is None or gap.num_rows == 0:
        plan["tables"][name] = {"replace": [], "append": [], "rows": t["rows"], "new_rows": 0}
        continue
    key = "relationship_cid" if "relationship_cid" in schema.names else "cid"
    props = pc.unique(gap["property_cid"])
    old_keys = set()
    for f in files:
        o = pq.read_table(f, columns=[key, "property_cid"], filters=[("property_cid", "in", props.to_pylist())])
        old_keys |= set(zip(o[key].to_pylist(), o["property_cid"].to_pylist()))
    gk = list(zip(gap[key].to_pylist(), gap["property_cid"].to_pylist()))
    assert old_keys <= set(gk), f"{name}: {len(old_keys - set(gk))} #197 rows of changed properties are missing from the export"
    mask = pa.array([k not in old_keys for k in gk])
    add = gap.filter(mask)
    if add.num_rows == 0:
        plan["tables"][name] = {"replace": [], "append": [], "rows": t["rows"], "new_rows": 0}
        continue
    assert set(add.schema.names) == set(schema.names), f"{name}: export columns differ from #197's"
    add = add.select(schema.names).cast(schema.remove_metadata())
    md[b"elephant.part"] = str(len(files)).encode()
    os.makedirs(f"{out}/{name}", exist_ok=True)
    f = f"{out}/{name}/part-{len(files):05d}.parquet"
    pq.write_table(add.replace_schema_metadata(md), f, compression="zstd")
    plan["tables"][name] = {"replace": [], "append": [f], "rows": t["rows"] + add.num_rows, "new_rows": add.num_rows}
json.dump(plan, open(f"{out}/plan.json", "w"), indent=1)
print(json.dumps({k: v["new_rows"] for k, v in plan["tables"].items() if v["new_rows"] or v["replace"]}))
