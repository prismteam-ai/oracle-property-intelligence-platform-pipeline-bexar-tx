#!/usr/bin/env python3
"""Rebuild published TX/bexar County-group properties from the published County tables, unchanged and CHECKED.

For the properties named in <targets.json> (a list of property CIDs), write one ZIP per property
(<out>/props/<property_cid>.zip, data/*.json in the transform-output layout) with every entity, every relationship
and both roots (County, Seed), the way vendor/merge/published_records.py `carry` lays them out. Every entity is
rebuilt with the published null rule (candidates tried in order; the first whose dag-json CID equals the published
`cid` column wins) and the run stops on any entity it cannot reproduce. Relationship and root CIDs are checked by
hashing a sample with `elephant-cli hash` (packed, the layout of the published Bexar County archive; VERIFY_LAYOUT=linked
for a linked one) against the published `properties` table (verify mode).

Works in chunks of properties so memory stays bounded (each chunk reads only its rows from every table).

Usage
  rebuild_published_county.py build  <tables-dir> <schema-dir> <targets.json> <out> [--chunks N]
  rebuild_published_county.py verify <tables-dir> <out> <cli> [--sample N]
"""
import base64, collections, hashlib, json, os, random, shutil, subprocess, sys, tempfile, zipfile
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
META = {"cid", "property_cid", "data_group_cid", "atlas_scope"}
JSON_COLS = {"source_http_request", "polygon"}
RELS = {  # County-root key -> cardinality (as published_records.py)
    "property_has_address": "one", "property_has_lot": "one", "property_has_parcel": "many",
    "property_has_sales_history": "many", "property_has_tax": "many", "sales_history_has_person": "many",
    "sales_history_has_company": "many", "person_has_mailing_address": "many",
    "company_has_mailing_address": "many", "parcel_has_geometry": "many"}
ENTITIES = ["property", "parcel", "address", "lot", "tax", "sales_history", "person", "company", "geometry"]
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def cid(o):
    b = json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return "b" + base64.b32encode(bytes([1, 0xa9, 2, 0x12, 0x20]) + hashlib.sha256(b).digest()).decode().lower().rstrip("=")


def schema_req(schema_dir, c):
    s = json.load(open(os.path.join(schema_dir, f"class__{c}.json")))
    return set(s.get("required", [])), [set(b.get("required", [])) for b in s.get("oneOf", []) + s.get("anyOf", [])]


def rebuild(row, req, branches, stats, cls):
    base = {}
    for k, v in row.items():
        if k in META:
            continue
        if k in JSON_COLS and isinstance(v, str):
            v = json.loads(v)
        if isinstance(v, float) and v.is_integer():
            v = int(v)  # Parquet doubles; the published records came from JavaScript, which writes 282200, not 282200.0
        base[k] = v
    cands = [{k: v for k, v in base.items() if v is not None or k in req}]
    cands += [{k: v for k, v in base.items() if v is not None or k in req or k in b} for b in branches]
    cands += [base, {k: v for k, v in base.items() if v is not None}]
    for i, c in enumerate(cands):
        if cid(c) == row["cid"]:
            stats[f"{cls}_rule_{i}"] += 1
            return c
    raise SystemExit(f"cannot reproduce published {cls} {row['cid']} (property {row['property_cid']})")


def read(tdir, name, keep):
    t = pq.read_table(os.path.join(tdir, f"{name}.parquet"))
    return t.filter(pc.is_in(t["property_cid"], value_set=keep)).to_pylist()


def build(tdir, sdir, targets_path, out, chunks=12):
    targets = sorted(json.load(open(targets_path)))
    req = {c: schema_req(sdir, c) for c in ENTITIES}
    os.makedirs(os.path.join(out, "props"), exist_ok=True)
    stats = collections.Counter()
    for k in range(chunks):
        part = [p for p in targets if int(hashlib.sha1(p.encode()).hexdigest(), 16) % chunks == k]
        keep = pa.array(part)
        by = collections.defaultdict(lambda: collections.defaultdict(list))
        for name in ENTITIES + list(RELS) + ["address_has_parcel"]:
            for r in read(tdir, name, keep):
                by[r["property_cid"]][name].append(r)
        for prop, t in by.items():
            files, names, count = {}, {}, collections.Counter()
            seed_addr = {r["from_cid"] for r in t["address_has_parcel"]}
            for cls in ENTITIES:
                for r in t[cls]:
                    if r["cid"] in names:
                        continue
                    if cls in ("property", "parcel", "lot") or (cls == "address" and r["cid"] in seed_addr):
                        n = cls
                    else:
                        count[cls] += 1
                        n = f"{'mailing_address' if cls == 'address' else cls}_{count[cls]}"
                    names[r["cid"]] = n
                    files[f"{n}.json"] = rebuild(r, *req[cls], stats, cls)
            root = {}
            for key, card in RELS.items():
                links = []
                for i, r in enumerate(t[key], 1):
                    fn = f"relationship_{key}_{i}"
                    files[f"{fn}.json"] = {"from": {"/": f"./{names[r['from_cid']]}.json"}, "to": {"/": f"./{names[r['to_cid']]}.json"}}
                    links.append({"/": f"./{fn}.json"})
                if links:
                    root[key] = links[0] if card == "one" else links
            ahp = t["address_has_parcel"][:1]
            for r in ahp:
                files["address_has_parcel.json"] = {"from": {"/": f"./{names[r['from_cid']]}.json"}, "to": {"/": f"./{names[r['to_cid']]}.json"}}
            files[f"{COUNTY}.json"] = {"label": "County", "relationships": root}
            files[f"{SEED}.json"] = {"label": "Seed", "relationships": {"address_has_parcel": {"/": "./address_has_parcel.json"}}}
            z = os.path.join(out, "props", prop + ".zip")
            with zipfile.ZipFile(z + ".tmp", "w", zipfile.ZIP_DEFLATED) as zf:
                for n in sorted(files):
                    zf.writestr(zipfile.ZipInfo("data/" + n, ZIP_TIME), json.dumps(files[n]))
            os.replace(z + ".tmp", z)
            stats["properties"] += 1
            stats["geometry_rows"] += len(t["geometry"])
            stats["tax_rows"] += len(t["tax"])
            stats["sales_rows"] += len(t["sales_history"])
        print(f"chunk {k + 1}/{chunks}: {len(part)} targets, {stats['properties']} written", flush=True)
    missing = len(targets) - stats["properties"]
    stats["targets"] = len(targets)
    stats["targets_without_rows"] = missing
    json.dump(dict(stats), open(os.path.join(out, "rebuild-report.json"), "w"), indent=1)
    print(json.dumps(dict(stats)))
    if missing:
        sys.exit(f"{missing} targets have no published rows")


def verify(tdir, out, cli, sample=500):
    props = sorted(f[:-4] for f in os.listdir(os.path.join(out, "props")) if f.endswith(".zip"))
    random.seed(11)
    pick = random.sample(props, min(sample, len(props)))
    want = {r["property_cid"]: r for r in read(tdir, "properties", pa.array(pick))}
    work = tempfile.mkdtemp(prefix="verify-county-")
    try:
        os.makedirs(os.path.join(work, "in"))
        for p in pick:
            os.link(os.path.join(out, "props", p + ".zip"), os.path.join(work, "in", p + ".zip"))
        # The published TX/bexar County archive is packed (Elephant CLI 2 >= 94db3af): hash packed to compare.
        layout = [] if os.environ.get("VERIFY_LAYOUT", "packed") == "packed" else ["--linked"]
        r = subprocess.run([cli, "hash", os.path.join(work, "in"), *layout, "--output-zip", os.path.join(work, "h"),
                            "--output-csv", os.path.join(work, "h.csv")], capture_output=True, text=True)
        got = collections.defaultdict(dict)
        import csv
        for row in csv.DictReader(open(os.path.join(work, "h.csv"))):
            got[row["propertyCid"]][row["dataGroupCid"]] = row["dataCid"]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    res = collections.Counter()
    for p in pick:
        g, w = got.get(p), want.get(p)
        res["identical" if g and w and g.get(COUNTY) == w[COUNTY] and g.get(SEED) == w[SEED] else "differs"] += 1
    print(json.dumps({"checked": len(pick), **res, "hash_exit": r.returncode}))
    return res["differs"] == 0


if __name__ == "__main__":
    mode, a = sys.argv[1], sys.argv[2:]
    if mode == "build":
        build(a[0], a[1], a[2], a[3], int(a[a.index("--chunks") + 1]) if "--chunks" in a else 12)
    elif mode == "verify":
        sys.exit(0 if verify(a[0], a[1], a[2], int(a[a.index("--sample") + 1]) if "--sample" in a else 500) else 1)
