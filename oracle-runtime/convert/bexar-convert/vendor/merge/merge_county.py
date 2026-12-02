"""Merge one Bexar property's County-group outputs into the record set that replaces the
published County archive.

Inputs per property (all are County-group fragments in the output-contract layout):
  bcad     the BCAD transform output directory (seed = the published Atlas seed records)
  clerk    optional Clerk transform output ZIP (data/*.json, own County root)
  shapes   optional published geometry records of this property (see geometry JSONL below)

Rules
  * A Clerk deed that matches a BCAD deed (instrument number, else volume/book + page,
    leading zeros ignored) replaces BCAD's sales_history + deed and their edges; unmatched
    Clerk deeds are added; unmatched BCAD deeds stay.
  * Every record keeps its own source_http_request: Clerk records are copied unchanged
    under a clerk_ prefix, shapes keep their GIS request.
  * Published shapes are carried forward onto the same property: each becomes
    geometry_<n>.json linked by parcel_has_geometry from the seed parcel.json. A shape
    belongs to the property when its parcel_identifier and its seed parcel request equal
    this property's parcel.json (the seed decides the property CID, so this is the same
    property in Atlas). Written without latitude/longitude keys (the published records
    carry none), the shape and link hash to the published CIDs.
  * Anything no root reaches is removed: entity files (owners or grantees left without an
    edge, mailing addresses of removed owners) and relationship files no root lists.

Geometry JSONL (one published shape per line):
  {"parcel_identifier": "...", "property_cid": "...", "seed_request": {...parcel source_http_request...},
   "geometry": {"polygon": [...], "request_identifier": "...", "source_http_request": {...}}}

Usage
  merge_county.py property <bcad_dir> <out_dir> [--clerk <zip>] [--geometry <jsonl>]
  merge_county.py batch <bcad_root> <out_root> [--clerk-root <dir of <id>.zip>] [--geometry <jsonl>]
                       [--carry-forward <dir from published_records.py carry>]
      batch writes <out_root>/<id>/ per property and <out_root>/merge-report.json, which
      also lists published shapes whose property has no BCAD output (never silently lost).
"""
import argparse, collections, json, os, re, shutil, sys, zipfile

COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq.json"
SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu.json"


def _ref(link):
    return link["/"][2:] if link["/"].startswith("./") else link["/"]


def _links(v):
    return v if isinstance(v, list) else [v]


def _read(path):
    with open(path) as f:
        return json.load(f)


def _write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)


def _deed_key(d):
    n = str(d.get("instrument_number") or "").strip().lstrip("0")
    vp = (str(d.get("volume") or d.get("book") or "").strip().lstrip("0"), str(d.get("page") or "").strip().lstrip("0"))
    return n, vp


def _canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"))


def load_shapes(path):
    """parcel_identifier -> list of published shape lines."""
    out = collections.defaultdict(list)
    with open(path) as f:
        for line in f:
            if line.strip():
                s = json.loads(line)
                out[str(s["parcel_identifier"])].append(s)
    return out


def merge_property(bcad_dir, out_dir, clerk_zip=None, shapes=None):
    """Write the merged property to out_dir and return a report dict."""
    shutil.rmtree(out_dir, ignore_errors=True)
    shutil.copytree(bcad_dir, out_dir)
    p = lambda f: os.path.join(out_dir, f)
    root = _read(p(COUNTY))
    rel = root["relationships"]
    report = {"property": os.path.basename(os.path.normpath(bcad_dir)), "replaced": [], "added_unmatched": [],
              "geometry_added": 0, "geometry_rejected": 0}

    # ---- Clerk deeds replace matching BCAD deeds
    if clerk_zip:
        with zipfile.ZipFile(clerk_zip) as z:
            cfiles = {n[5:]: json.loads(z.read(n)) for n in z.namelist() if n.startswith("data/") and n.endswith(".json")}
        croot = cfiles.pop(COUNTY)["relationships"]
        sh2deed = {}
        for link in _links(rel.get("sales_history_has_deed", [])):
            o = _read(p(_ref(link)))
            sh2deed[_ref(o["from"])] = _ref(o["to"])
        bykey = {}
        for sh, deed in sh2deed.items():
            n, vp = _deed_key(_read(p(deed)))
            if n:
                bykey[("n", n)] = sh
            if all(vp):
                bykey[("vp", vp)] = sh
        removed = set()
        for link in _links(croot.get("sales_history_has_deed", [])):
            d = cfiles[_ref(cfiles[_ref(link)]["to"])]
            n, vp = _deed_key(d)
            target = (bykey.get(("n", n)) if n else None) or (bykey.get(("vp", vp)) if all(vp) else None)
            if target:
                removed |= {target, sh2deed[target]}
                report["replaced"].append({"clerk_instrument": d.get("instrument_number"), "bcad_sales_history": target})
            else:
                report["added_unmatched"].append(d.get("instrument_number"))
        for k in list(rel):
            keep = []
            for link in _links(rel[k]):
                o = _read(p(_ref(link)))
                if _ref(o["from"]) in removed or _ref(o["to"]) in removed:
                    continue
                keep.append(link)
            if isinstance(rel[k], list):
                rel[k] = keep
            elif keep:
                rel[k] = keep[0]
            else:
                del rel[k]
        pre = lambda f: "clerk_" + f
        for f, o in cfiles.items():
            if set(o) == {"from", "to"}:
                o = {"from": {"/": "./" + pre(_ref(o["from"]))}, "to": {"/": "./" + pre(_ref(o["to"]))}}
            _write(p(pre(f)), o)
        for k, v in croot.items():
            cur = rel.get(k, [])
            rel[k] = _links(cur) + [{"/": "./" + pre(_ref(x))} for x in _links(v)]
        for i, link in enumerate(_links(croot.get("sales_history_has_deed", [])), 1):
            sh = _ref(cfiles[_ref(link)]["from"])
            f = f"clerk_relationship_property_has_sales_history_{i}.json"
            _write(p(f), {"from": {"/": "./property.json"}, "to": {"/": "./" + pre(sh)}})
            rel["property_has_sales_history"] = _links(rel.get("property_has_sales_history", [])) + [{"/": "./" + f}]

    # ---- published shapes onto the same property
    if shapes:
        parcel = _read(p("parcel.json"))
        n = 0
        for s in shapes:
            same = str(s["parcel_identifier"]) == str(parcel["parcel_identifier"]) and \
                _canon(s["seed_request"]) == _canon(parcel["source_http_request"])
            if not same:
                report["geometry_rejected"] += 1
                continue
            n += 1
            g = {k: v for k, v in s["geometry"].items() if k not in ("latitude", "longitude") or v is not None}
            _write(p(f"geometry_{n}.json"), g)
            _write(p(f"relationship_parcel_has_geometry_{n}.json"),
                   {"from": {"/": "./parcel.json"}, "to": {"/": f"./geometry_{n}.json"}})
            rel["parcel_has_geometry"] = _links(rel.get("parcel_has_geometry", [])) + \
                [{"/": f"./relationship_parcel_has_geometry_{n}.json"}]
        report["geometry_added"] = n

    _write(p(COUNTY), root)

    # ---- remove everything no root reaches
    reached = {COUNTY, SEED}
    for rf in (COUNTY, SEED):
        if not os.path.exists(p(rf)):
            continue
        for v in _read(p(rf))["relationships"].values():
            for link in _links(v):
                if link is None:
                    continue
                f = _ref(link)
                reached.add(f)
                o = _read(p(f))
                reached |= {_ref(o["from"]), _ref(o["to"])}
    pruned = collections.Counter()
    for f in sorted(os.listdir(out_dir)):
        if f.endswith(".json") and f not in reached:
            os.remove(p(f))
            kind = "relationship" if f.startswith(("relationship_", "clerk_relationship_")) else \
                re.sub(r"(_\d+)+$", "", f[:-5].replace("clerk_", ""))
            pruned[kind] += 1
    report["pruned"] = dict(pruned)
    return report


def batch(bcad_root, out_root, clerk_root=None, geometry=None, carry_root=None):
    """Merge every BCAD property; copy every carried-forward published property unchanged."""
    shapes = load_shapes(geometry) if geometry else {}
    os.makedirs(out_root, exist_ok=True)
    reports, used = [], set()
    for rid in sorted(os.listdir(bcad_root)):
        src = os.path.join(bcad_root, rid)
        if not os.path.isdir(src):
            continue
        cz = os.path.join(clerk_root, f"{rid}.zip") if clerk_root else None
        r = merge_property(src, os.path.join(out_root, rid), cz if cz and os.path.exists(cz) else None, shapes.get(rid))
        if r["geometry_added"]:
            used.add(rid)
        reports.append(r)
    # Published properties BCAD does not cover (ids not in the account list, placeholder ids,
    # id 9999), rebuilt unchanged by published_records.py carry: copied as they are, with
    # their own shapes, under their property CID (several can share one parcel id).
    carried_props, carried_shapes = set(), 0
    if carry_root:
        for pcid in sorted(os.listdir(carry_root)):
            src = os.path.join(carry_root, pcid)
            if not os.path.isdir(src):
                continue
            if os.path.basename(pcid) in {r["property"] for r in reports}:
                raise ValueError(f"carried property {pcid} collides with a BCAD property directory")
            dst = os.path.join(out_root, pcid)
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst)
            carried_props.add(pcid)
            carried_shapes += sum(1 for f in os.listdir(dst) if f.startswith("geometry_"))
    published = sum(len(v) for v in shapes.values())
    carried = sum(r["geometry_added"] for r in reports)
    merged = {r["property"] for r in reports}
    orphan_shapes = [{"parcel_identifier": k, "property_cid": s.get("property_cid")}
                     for k, v in shapes.items() if k not in merged for s in v
                     if s.get("property_cid") not in carried_props]
    summary = {"properties": len(reports), "carried_forward_properties": len(carried_props),
               "published_shapes": published, "shapes_carried": carried + carried_shapes,
               "shapes_on_bcad_properties": carried, "shapes_on_carried_properties": carried_shapes,
               "shapes_rejected_seed_mismatch": sum(r["geometry_rejected"] for r in reports),
               "shapes_without_bcad_property": len(orphan_shapes),
               "deeds_replaced": sum(len(r["replaced"]) for r in reports),
               "clerk_deeds_added_unmatched": sum(len(r["added_unmatched"]) for r in reports),
               "pruned": dict(sum((collections.Counter(r["pruned"]) for r in reports), collections.Counter()))}
    _write(os.path.join(out_root, "merge-report.json"),
           {"summary": summary, "properties": reports, "shapes_without_bcad_property": orphan_shapes})
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    a1 = sub.add_parser("property")
    a1.add_argument("bcad_dir")
    a1.add_argument("out_dir")
    a1.add_argument("--clerk")
    a1.add_argument("--geometry")
    a2 = sub.add_parser("batch")
    a2.add_argument("bcad_root")
    a2.add_argument("out_root")
    a2.add_argument("--clerk-root")
    a2.add_argument("--geometry")
    a2.add_argument("--carry-forward", help="dir of published properties rebuilt by published_records.py carry")
    a = ap.parse_args(argv)
    if a.mode == "property":
        shapes = load_shapes(a.geometry).get(os.path.basename(os.path.normpath(a.bcad_dir))) if a.geometry else None
        print(json.dumps(merge_property(a.bcad_dir, a.out_dir, a.clerk, shapes)))
    else:
        print(json.dumps(batch(a.bcad_root, a.out_root, a.clerk_root, a.geometry, a.carry_forward)))


if __name__ == "__main__":
    main()
