"""Published Seed (parcel, address) and County `property` records per BCAD account, from local files.

Local equivalent of sa-permits/scripts/fetch-published.py (which reads IPFS blocks per account):
  seeds     ~/bexar-data/converted/_work/published-seeds.jsonl (one line per BCAD account:
            parcel_identifier, property_cid, parcel, address), CIDs verified against Atlas
  property  county_property.parquet (Atlas TX/bexar/county), rebuilt with the same null rule as
            vendor/merge/published_records.py entity(): drop None unless the class requires the key;
            source_http_request / polygon JSON strings decoded; META columns dropped.
Returns {pid: {"property_cid", "parcel", "address", "property"}} for the requested pids that have
exactly one published seed line and one property row with the same property_cid.
"""
import json
import os

import pyarrow.parquet as pq

META = {"cid", "property_cid", "data_group_cid", "atlas_scope"}
JSON_COLS = {"source_http_request", "polygon"}


def required(schema_dir, cls):
    s = json.load(open(os.path.join(schema_dir, f"class__{cls}.json")))
    r = set(s.get("required", []))
    if cls != "address":
        for sub in s.get("oneOf", []) + s.get("anyOf", []):
            r |= set(sub.get("required", []))
    return r


def entity(row, req):
    o = {}
    for k, v in row.items():
        if k in META:
            continue
        if v is None and k not in req:
            continue
        if k in JSON_COLS and isinstance(v, str):
            v = json.loads(v)
        o[k] = v
    return o


def load(pids, seeds_path, property_parquet, schema_dir):
    want = set(str(p) for p in pids)
    out = {}
    if not want:
        return out
    with open(seeds_path) as f:
        for line in f:
            # lines start with {"parcel_identifier": "<pid>", ...  (json.dumps default key order)
            pid = line[23:line.index('"', 23)] if line.startswith('{"parcel_identifier": "') else json.loads(line)["parcel_identifier"]
            if pid in want:
                d = json.loads(line)
                assert d["parcel_identifier"] == pid and d["parcel"]["parcel_identifier"] == pid, pid
                out[pid] = {"property_cid": d["property_cid"], "parcel": d["parcel"], "address": d["address"]}
    req = required(schema_dir, "property")
    t = pq.read_table(property_parquet, filters=[("parcel_identifier", "in", sorted(out))]).to_pylist() if out else []
    props = {}
    for r in t:
        p = out.get(r["parcel_identifier"])
        if p and r["property_cid"] == p["property_cid"]:
            props[r["parcel_identifier"]] = entity(r, req)
    for pid in list(out):
        if pid in props:
            out[pid]["property"] = props[pid]
        else:
            del out[pid]
    return out
