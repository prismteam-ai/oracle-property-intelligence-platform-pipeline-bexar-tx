"""Export the published Bexar County-group shapes as the geometry JSONL merge_county.py reads.

Inputs are the published Atlas table parts of TX/bexar/county (export-tables Parquet):
geometry, parcel_has_geometry and parcel. Each output line is one published shape with the
property it belongs to:
  {"parcel_identifier", "property_cid", "geometry_cid", "parcel_has_geometry_cid",
   "seed_request": <the seed parcel's source_http_request>,
   "geometry": {"polygon": [...], "request_identifier": ..., "source_http_request": {...}}}
Null latitude/longitude are left out (the published records carry none; with them the record
would hash to a different CID).

Usage: published_shapes.py <geometry.parquet> <parcel_has_geometry.parquet> <parcel.parquet> <out.jsonl>
Needs pyarrow.
"""
import collections, json, sys

import pyarrow.parquet as pq


def main(geom_path, phg_path, parcel_path, out_path):
    parcels = {}
    t = pq.read_table(parcel_path, columns=["cid", "property_cid", "parcel_identifier", "source_http_request"])
    for cid, prop, pid, req in zip(*(t.column(c).to_pylist() for c in t.column_names)):
        parcels[(cid, prop)] = (pid, req)
    del t
    links = {}
    t = pq.read_table(phg_path, columns=["relationship_cid", "from_cid", "to_cid", "property_cid"])
    for rcid, frm, to, prop in zip(*(t.column(c).to_pylist() for c in t.column_names)):
        links[(to, prop)] = (frm, rcid)
    del t
    stats = collections.Counter()
    with open(out_path, "w") as out:
        f = pq.ParquetFile(geom_path)
        for batch in f.iter_batches(batch_size=20000):
            cols = batch.to_pydict()
            for i in range(batch.num_rows):
                stats["geometry_rows"] += 1
                key = (cols["cid"][i], cols["property_cid"][i])
                if key not in links:
                    stats["no_parcel_link"] += 1
                    continue
                frm, rcid = links[key]
                if (frm, cols["property_cid"][i]) not in parcels:
                    stats["no_parcel"] += 1
                    continue
                pid, seed_req = parcels[(frm, cols["property_cid"][i])]
                g = {}
                for k in ("latitude", "longitude"):
                    if cols.get(k) and cols[k][i] is not None:
                        g[k] = cols[k][i]
                if cols["polygon"][i] is not None:
                    g["polygon"] = json.loads(cols["polygon"][i])
                g["request_identifier"] = cols["request_identifier"][i]
                g["source_http_request"] = json.loads(cols["source_http_request"][i])
                out.write(json.dumps({"parcel_identifier": pid, "property_cid": cols["property_cid"][i],
                                      "geometry_cid": cols["cid"][i], "parcel_has_geometry_cid": rcid,
                                      "seed_request": json.loads(seed_req), "geometry": g}) + "\n")
                stats["exported"] += 1
                try:
                    stats["positive_id" if int(pid) > 0 else "nonpositive_id"] += 1
                except (TypeError, ValueError):
                    stats["non_numeric_id"] += 1
    stats["parcels"] = len(parcels)
    stats["parcel_has_geometry_rows"] = len(links)
    print(json.dumps(stats))


if __name__ == "__main__":
    main(*sys.argv[1:5])
