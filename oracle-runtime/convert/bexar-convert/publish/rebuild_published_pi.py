#!/usr/bin/env python3
"""Rebuild every published TX/bexar/property_improvement property from the published tables.

The new Property Improvement archive supersedes the published one, so it must carry every
published permit unchanged (append, never drop). The published tables are the only copy we
have of those records, so each one is rebuilt and CHECKED: its dag-json CID must equal the
`cid` column Atlas published. A record that cannot be reproduced stops the run.

Inputs (read-only):
  <pi-dir>       the published PI table parts (property, property_improvement,
                 property_has_property_improvement, properties, ...) by table name
  <county-dir>   the published County parts parcel/address/address_has_parcel/property
                 (the PI tables lose address fields: the address schema is a oneOf, so the
                 exporter writes only id columns; the Seed group is shared, so the County
                 tables give the exact same seed records, checked by CID)
  <schema-dir>   class__<name>.json from the live manifest
Output: <out>/props/<property_cid>.zip (data/*.json, the transform-output layout) and
        <out>/index.jsonl (property_cid, parcel_identifier, seed_key, permit numbers).

Usage: rebuild_published_pi.py <pi-dir> <county-dir> <schema-dir> <out>
"""
import base64, collections, hashlib, json, os, sys, zipfile
import pyarrow.parquet as pq

SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
PI = "bafkreicyzywzwhmguojpi2otgrwsyi37le3u4lnavljbxu76cnrudxaxfu"
META = {"cid", "property_cid", "data_group_cid", "atlas_scope", "relationship_cid", "from_cid", "to_cid"}
JSON_COLS = {"source_http_request"}
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def cid(o):
    b = json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return "b" + base64.b32encode(bytes([1, 0xa9, 2, 0x12, 0x20]) + hashlib.sha256(b).digest()).decode().lower().rstrip("=")


def seed_key(parcel, address):
    return cid(parcel) + ":" + cid(address)


def required(schema_dir, cls):
    s = json.load(open(os.path.join(schema_dir, f"class__{cls}.json")))
    r = set(s.get("required", []))
    branches = [set(b.get("required", [])) for b in s.get("oneOf", []) + s.get("anyOf", [])]
    return r, branches


def rows(path, keep=None, col="property_cid"):
    t = pq.read_table(path)
    names = t.column_names
    data = [t.column(c).to_pylist() for c in names]
    k = names.index(col)
    for i in range(t.num_rows):
        if keep is None or data[k][i] in keep:
            yield {c: data[j][i] for j, c in enumerate(names)}


def rebuild(row, req, branches, stats, cls):
    """Return the record whose CID equals the published cid, trying the null rules in turn."""
    base = {}
    for k, v in row.items():
        if k in META:
            continue
        if k in JSON_COLS and isinstance(v, str):
            v = json.loads(v)
        base[k] = v
    nulls = [k for k, v in base.items() if v is None]
    cands = [{k: v for k, v in base.items() if v is not None or k in req}]
    for b in branches:
        cands.append({k: v for k, v in base.items() if v is not None or k in req or k in b})
    cands.append(base)
    cands.append({k: v for k, v in base.items() if v is not None})
    for i, c in enumerate(cands):
        if cid(c) == row["cid"]:
            stats[f"{cls}_rule_{i}"] += 1
            return c
    raise SystemExit(f"cannot reproduce published {cls} {row['cid']} (property {row['property_cid']}, nulls {nulls})")


def main(pi_dir, county_dir, schema_dir, out):
    stats = collections.Counter()
    req = {c: required(schema_dir, c) for c in ("property", "parcel", "address", "property_improvement")}
    props = {r["property_cid"]: r for r in rows(os.path.join(pi_dir, "properties.parquet"))}
    keep = set(props)
    print(f"published PI properties {len(keep)}", flush=True)
    prop_rec = {r["property_cid"]: r for r in rows(os.path.join(pi_dir, "property.parquet"), keep)}
    permits = {r["cid"]: r for r in rows(os.path.join(pi_dir, "property_improvement.parquet"), keep)}
    links = collections.defaultdict(list)
    for r in rows(os.path.join(pi_dir, "property_has_property_improvement.parquet"), keep):
        links[r["property_cid"]].append(r)
    # Seed records from the County group (same seed, same property CID)
    c_parcel = {r["property_cid"]: r for r in rows(os.path.join(county_dir, "parcel.parquet"), keep)}
    c_ahp = {r["property_cid"]: r for r in rows(os.path.join(county_dir, "address_has_parcel.parquet"), keep)}
    need = {r["from_cid"] for r in c_ahp.values()}
    c_addr = {}
    for r in rows(os.path.join(county_dir, "address.parquet"), keep):
        if r["cid"] in need:
            c_addr[(r["property_cid"], r["cid"])] = r
    os.makedirs(os.path.join(out, "props"), exist_ok=True)
    idx = open(os.path.join(out, "index.jsonl.tmp"), "w")
    for n, (pc, pr) in enumerate(props.items(), 1):
        if pr[SEED] != pc:
            raise SystemExit(f"property {pc}: seed root {pr[SEED]} differs")
        ahp = c_ahp[pc]
        parcel = rebuild(c_parcel[pc], *req["parcel"], stats, "parcel")
        address = rebuild(c_addr[(pc, ahp["from_cid"])], *req["address"], stats, "address")
        if ahp["to_cid"] != c_parcel[pc]["cid"]:
            raise SystemExit(f"property {pc}: address_has_parcel does not point at its parcel")
        prop = rebuild(prop_rec[pc], *req["property"], stats, "property")
        files = {"parcel.json": parcel, "address.json": address, "property.json": prop,
                 "address_has_parcel.json": {"from": {"/": "./address.json"}, "to": {"/": "./parcel.json"}},
                 f"{SEED}.json": {"label": "Seed", "relationships": {"address_has_parcel": {"/": "./address_has_parcel.json"}}}}
        rel_links, numbers = [], []
        for i, l in enumerate(links[pc], 1):
            if l["from_cid"] != prop_rec[pc]["cid"]:
                raise SystemExit(f"property {pc}: permit edge from {l['from_cid']} is not the property")
            p = rebuild(permits[l["to_cid"]], *req["property_improvement"], stats, "property_improvement")
            files[f"property_improvement_{i}.json"] = p
            files[f"relationship_property_property_improvement_{i}.json"] = {
                "from": {"/": "./property.json"}, "to": {"/": f"./property_improvement_{i}.json"}}
            rel_links.append({"/": f"./relationship_property_property_improvement_{i}.json"})
            numbers.append(p.get("permit_number"))
        files[f"{PI}.json"] = {"label": "Property Improvement", "relationships": {"property_has_property_improvement": rel_links}}
        z = os.path.join(out, "props", pc + ".zip")
        with zipfile.ZipFile(z + ".tmp", "w", zipfile.ZIP_DEFLATED) as zf:
            for name in sorted(files):
                zf.writestr(zipfile.ZipInfo("data/" + name, ZIP_TIME), json.dumps(files[name]))
        os.replace(z + ".tmp", z)
        idx.write(json.dumps({"property_cid": pc, "parcel_identifier": parcel["parcel_identifier"],
                              "seed_key": seed_key(parcel, address), "pi_root": pr[PI], "permits": len(numbers),
                              "permit_numbers": numbers}) + "\n")
        stats["properties"] += 1
        stats["permits"] += len(numbers)
        if n % 20000 == 0:
            print(f"{n} properties", flush=True)
    idx.close()
    os.replace(os.path.join(out, "index.jsonl.tmp"), os.path.join(out, "index.jsonl"))
    print(json.dumps(dict(stats)), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
