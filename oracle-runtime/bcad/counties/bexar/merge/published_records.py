"""Rebuild published Bexar County-group records from the published Atlas table parts.

Two outputs, both from the TX/bexar/county export-tables Parquet parts (one file per table
in <tables-dir>/<table>.parquet):

  carry   For every published property whose parcel_identifier is not a BCAD account (the
          ids missing from the account list, placeholder ids <= 0, id 9999), one directory
          <out>/<property_cid>/ in the output-contract layout: every entity, every
          relationship and both roots (County, Seed), so the merge can carry the property
          forward unchanged.
  seeds   For every BCAD account already in Atlas, the published seed records
          (parcel.json, address.json): one JSON line per property, used to swap the
          account-list seed before transform so the property CID stays the published one.

"Unchanged" is checked, not assumed: an entity is written with the keys the table has,
dropping null values except for keys its class schema requires (the published records
were written that way; with every null kept or every null dropped the CIDs differ).
`verify` hashes rebuilt directories with `elephant-cli hash` (packed, as Atlas publishes) and
compares each property's County and Seed root CIDs with the published `properties` table.

Usage
  published_records.py carry  <tables-dir> <accounts.csv> <schema-dir> <out-dir>
  published_records.py seeds  <tables-dir> <accounts.csv> <schema-dir> <out.jsonl>
  published_records.py verify <tables-dir> <rebuilt-dir> <cli> [--sample N]
<schema-dir> holds the lexicon class schemas as class__<name>.json (from the live manifest).
Needs pyarrow.
"""
import collections, csv, json, os, random, shutil, subprocess, sys, tempfile

import pyarrow.parquet as pq

COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
META = {"cid", "property_cid", "data_group_cid", "atlas_scope"}
JSON_COLS = {"source_http_request", "polygon"}
# relationship table -> (key in the County root, from class, to class, root cardinality "one"/"many")
RELS = {
    "property_has_address": ("property", "address", "one"),
    "property_has_lot": ("property", "lot", "one"),
    "property_has_parcel": ("property", "parcel", "many"),
    "property_has_sales_history": ("property", "sales_history", "many"),
    "property_has_tax": ("property", "tax", "many"),
    "sales_history_has_person": ("sales_history", "person", "many"),
    "sales_history_has_company": ("sales_history", "company", "many"),
    "person_has_mailing_address": ("person", "address", "many"),
    "company_has_mailing_address": ("company", "address", "many"),
    "parcel_has_geometry": ("parcel", "geometry", "many"),
}
ENTITIES = ["property", "parcel", "address", "lot", "tax", "sales_history", "person", "company", "geometry"]


def table(tdir, name, columns=None, filt=None):
    """Rows of one table as dicts, optionally only those whose property_cid is in filt."""
    t = pq.read_table(os.path.join(tdir, f"{name}.parquet"), columns=columns)
    cols = t.column_names
    data = [t.column(c).to_pylist() for c in cols]
    pc = cols.index("property_cid")
    for i in range(t.num_rows):
        if filt is None or data[pc][i] in filt:
            yield {c: data[j][i] for j, c in enumerate(cols)}


def required(schema_dir):
    """Required keys per class. address has two oneOf variants (unnormalized, structured):
    stored as address:unnormalized and address:structured."""
    req = {}
    for c in ENTITIES:
        s = json.load(open(os.path.join(schema_dir, f"class__{c}.json")))
        if c == "address":
            v = s["oneOf"]
            req["address:unnormalized"] = set(v[0].get("required", []))
            req["address:structured"] = set(v[1].get("required", []))
            req[c] = set()
        else:
            req[c] = set(s.get("required", []))
    return req


STRUCTURED = ("street_name", "street_number", "street_suffix_type", "street_pre_directional_text",
              "street_post_directional_text", "route_number")


def entity(row, cls, req):
    keep = req[cls]
    if cls == "address":
        # A structured address keeps the structured variant's required nulls; otherwise it is
        # the unnormalized variant, which keeps unnormalized_address even when it is null
        # (placeholder-id GIS features carry an address with no fields at all).
        structured = row.get("unnormalized_address") is None and any(row.get(k) is not None for k in STRUCTURED)
        keep = req["address:structured" if structured else "address:unnormalized"]
    o = {}
    for k, v in row.items():
        if k in META:
            continue
        if v is None and k not in keep:
            continue
        if k in JSON_COLS and isinstance(v, str):
            v = json.loads(v)
        o[k] = v
    return o


def account_ids(accounts_csv):
    return {r["request_identifier"] for r in csv.DictReader(open(accounts_csv))}


def carry(tdir, accounts_csv, schema_dir, out):
    accounts = account_ids(accounts_csv)
    parcels = list(table(tdir, "parcel"))
    targets = {p["property_cid"] for p in parcels if p["parcel_identifier"] not in accounts}
    print(f"published properties {len(parcels)}; to carry forward {len(targets)}", flush=True)
    req = required(schema_dir)
    by = collections.defaultdict(lambda: collections.defaultdict(list))  # property -> table -> rows
    for name in ENTITIES:
        rows = parcels if name == "parcel" else table(tdir, name, filt=targets)
        for r in rows:
            if r["property_cid"] in targets:
                by[r["property_cid"]][name].append(r)
    for name in list(RELS) + ["address_has_parcel"]:
        for r in table(tdir, name, filt=targets):
            by[r["property_cid"]][name].append(r)
    stats = collections.Counter()
    os.makedirs(out, exist_ok=True)
    for prop, t in by.items():
        d = os.path.join(out, prop)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        names, count = {}, collections.Counter()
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
                with open(os.path.join(d, f"{n}.json"), "w") as f:
                    json.dump(entity(r, cls, req), f)
        root = {}
        for key, (_, _, card) in RELS.items():
            links = []
            for i, r in enumerate(t[key], 1):
                fn = f"relationship_{key}_{i}"
                with open(os.path.join(d, f"{fn}.json"), "w") as f:
                    json.dump({"from": {"/": f"./{names[r['from_cid']]}.json"}, "to": {"/": f"./{names[r['to_cid']]}.json"}}, f)
                links.append({"/": f"./{fn}.json"})
            if links:
                root[key] = links[0] if card == "one" else links
        for r in t["address_has_parcel"][:1]:
            with open(os.path.join(d, "address_has_parcel.json"), "w") as f:
                json.dump({"from": {"/": f"./{names[r['from_cid']]}.json"}, "to": {"/": f"./{names[r['to_cid']]}.json"}}, f)
        with open(os.path.join(d, f"{COUNTY}.json"), "w") as f:
            json.dump({"label": "County", "relationships": root}, f)
        with open(os.path.join(d, f"{SEED}.json"), "w") as f:
            json.dump({"label": "Seed", "relationships": {"address_has_parcel": {"/": "./address_has_parcel.json"}}}, f)
        stats["properties"] += 1
        stats["files"] += len(os.listdir(d))
        stats["geometry"] += len(t["geometry"])
    print(json.dumps(stats), flush=True)


def seeds(tdir, accounts_csv, schema_dir, out):
    accounts = account_ids(accounts_csv)
    req = required(schema_dir)
    parcels = [p for p in table(tdir, "parcel") if p["parcel_identifier"] in accounts]
    per_id = collections.Counter(p["parcel_identifier"] for p in parcels)
    keep = {p["property_cid"] for p in parcels}
    links = {r["property_cid"]: r for r in table(tdir, "address_has_parcel", filt=keep)}
    need = {r["from_cid"] for r in links.values()}
    addrs = {}
    for r in table(tdir, "address", filt=keep):
        if r["cid"] in need:
            addrs[(r["property_cid"], r["cid"])] = r
    stats = collections.Counter()
    with open(out, "w") as f:
        for p in parcels:
            if per_id[p["parcel_identifier"]] > 1:
                stats["skipped_id_with_several_properties"] += 1
                continue
            link = links.get(p["property_cid"])
            a = addrs.get((p["property_cid"], link["from_cid"])) if link else None
            if not a or link["to_cid"] != p["cid"]:
                stats["no_seed_address"] += 1
                continue
            f.write(json.dumps({"parcel_identifier": p["parcel_identifier"], "property_cid": p["property_cid"],
                                "parcel": entity(p, "parcel", req), "address": entity(a, "address", req)}) + "\n")
            stats["written"] += 1
    print(json.dumps(stats), flush=True)


def verify(tdir, rebuilt, cli, sample=0):
    """Hash rebuilt property dirs (packed, the layout Atlas publishes) and compare each
    property's County and Seed root CIDs with the published `properties` table."""
    dirs = sorted(os.listdir(rebuilt))
    if sample:
        random.seed(11)
        dirs = random.sample(dirs, min(sample, len(dirs)))
    want = {r["property_cid"]: r for r in table(tdir, "properties", filt=set(dirs))}
    work = tempfile.mkdtemp(prefix="verify-")
    try:
        src = os.path.join(work, "in")
        os.makedirs(src)
        for d in dirs:  # the CLI does not follow symlinked property directories
            shutil.copytree(os.path.join(rebuilt, d), os.path.join(src, d))
        p = subprocess.run([cli, "hash", src, "--output-zip", os.path.join(work, "h"), "--output-csv",
                            os.path.join(work, "h.csv")], capture_output=True, text=True)
        rows = list(csv.DictReader(open(os.path.join(work, "h.csv")))) if os.path.exists(os.path.join(work, "h.csv")) else []
    finally:
        pass
    got = collections.defaultdict(dict)
    for r in rows:
        got[r["propertyCid"]][r["dataGroupCid"]] = r["dataCid"]
    res = collections.Counter()
    bad = []
    for d in dirs:
        w = want.get(d)
        g = got.get(d)
        if not g:
            res["property_cid_differs_or_hash_failed"] += 1
            bad.append(d)
            continue
        ok = g.get(COUNTY) == w[COUNTY] and g.get(SEED) == w[SEED]
        res["identical" if ok else "county_root_differs"] += 1
        if not ok:
            bad.append(d)
    shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"checked": len(dirs), **res, "examples": bad[:5], "hash_exit": p.returncode}))


if __name__ == "__main__":
    mode, args = sys.argv[1], sys.argv[2:]
    if mode == "carry":
        carry(*args[:4])
    elif mode == "seeds":
        seeds(*args[:4])
    elif mode == "verify":
        n = int(args[args.index("--sample") + 1]) if "--sample" in args else 0
        verify(args[0], args[1], args[2], n)
    else:
        sys.exit(__doc__)
