#!/usr/bin/env python3
"""Build the full TX/bexar County group directory (County PR #2): one ZIP per property, BCAD's record for every account.

  kept published   every published property in <keep.json> (property CIDs): BCAD's converted output for its account
                   (the published seed was swapped in by the runner, so parcel.json and address.json must equal the
                   rebuilt published ones byte for byte in content, else the run stops: the property keeps its ID),
                   plus the published shapes of that property (geometry_<n>.json and their parcel_has_geometry links,
                   copied unchanged from the CID-checked rebuild; BCAD has none), plus the Tax Office 2003-2020 records.
                   A kept property whose BCAD conversion is not `valid` keeps its published record (hard link) and is
                   listed in the report under kept_published_record.
  gap              every BCAD account in <gap ids file> whose BCAD conversion is `valid`: the BCAD output plus the
                   Tax Office 2003-2020 records (as merge_county_group.py).
Tax Office records are attached as in merge_county_group.py (tax_<year>.json and relationship_property_tax_<year>.json
added and listed under property_has_tax in the County root); its seed must equal BCAD's, and a year or file name BCAD
already has stops the run. Nothing else is added: properties not kept (placeholders, retired, held 2027) are absent.

Usage: merge_full_county.py <published-rebuilt-dir> <keep.json> <gap-ids.txt> <out-group-dir> <report.json> [--workers N]
       [--check: run every check, write nothing | --consume: delete each property's input ZIPs once its output is written]
       [--ids <pub-ids.json>: property CID -> BCAD Property ID, instead of reading every kept parcel.json]
       [--only <ids.txt>: merge only these accounts (one chunk of the county; <published-rebuilt-dir> then needs only
        their published records)] [--tax <dir>: Tax Office props directory, default ~/bexar-data/converted/tax-office/props]
"""
import collections, concurrent.futures as cf, json, os, re, shutil, sys, zipfile

H = os.path.expanduser("~/bexar-data/converted")
COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
GEO = re.compile(r"(geometry_\d+|relationship_parcel_has_geometry_\d+)\.json")


def shard(i):
    return i[-3:].rjust(3, "0")


def ledger(track):
    st = {}
    with open(os.path.join(H, track, "ledger.jsonl"), "rb") as f:
        data = f.read()
    for l in data[:data.rfind(b"\n") + 1].splitlines():
        r = json.loads(l)
        st[r["id"]] = r["status"]
    return st


def read_zip(p):
    with zipfile.ZipFile(p) as z:
        return {n[5:]: json.loads(z.read(n)) for n in z.namelist() if n.startswith("data/")}


def links_of(root, key):
    v = root.get(key) or []
    return list(v) if isinstance(v, list) else [v]


def one(job):
    """Merge one property; returns (name, stats) or raises SystemExit with the reason."""
    i, pc, pub, out, tax_valid, mode, tax_dir = job
    st = collections.Counter()
    files = read_zip(os.path.join(H, "bcad", "props", shard(i), i + ".zip"))
    root = files[f"{COUNTY}.json"]["relationships"]
    if pc:
        p = read_zip(os.path.join(pub, "props", pc + ".zip"))
        for f in ("parcel.json", "address.json"):
            if p[f] != files[f]:
                raise RuntimeError(f"{i}: BCAD {f} differs from the published seed of {pc}")
        if any(GEO.fullmatch(n) for n in files) or root.get("parcel_has_geometry"):
            raise RuntimeError(f"{i}: BCAD output already has shapes")
        geo = links_of(p[f"{COUNTY}.json"]["relationships"], "parcel_has_geometry")
        for n in p:
            if GEO.fullmatch(n):
                files[n] = p[n]
        if geo:
            root["parcel_has_geometry"] = geo
            st["shapes"] += sum(1 for n in p if n.startswith("geometry_"))
            st["with_shapes"] += 1
    if tax_valid:
        tx = read_zip(os.path.join(tax_dir, shard(i), i + ".zip"))
        for f in ("parcel.json", "address.json"):
            if tx[f] != files[f]:
                raise RuntimeError(f"{i}: Tax Office seed {f} differs from BCAD's")
        links = links_of(root, "property_has_tax")
        years = sorted(int(n[4:8]) for n in tx if re.fullmatch(r"tax_\d{4}\.json", n))
        for y in years:
            for n in (f"tax_{y}.json", f"relationship_property_tax_{y}.json"):
                if n in files:
                    raise RuntimeError(f"{i}: {n} already in BCAD's output")
            files[f"tax_{y}.json"] = tx[f"tax_{y}.json"]
            files[f"relationship_property_tax_{y}.json"] = tx[f"relationship_property_tax_{y}.json"]
            links.append({"/": f"./relationship_property_tax_{y}.json"})
        if years:
            root["property_has_tax"] = links
            st["with_tax_office"] += 1
            st["tax_office_years"] += len(years)
    st["bcad_tax_years"] += sum(1 for n in files if re.fullmatch(r"tax_(202[1-6])\.json", n))
    st["deeds"] += sum(1 for n in files if re.fullmatch(r"deed_\d+\.json", n))
    if mode == "check":
        return st
    with zipfile.ZipFile(os.path.join(out, f"{i}.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(files):
            # compress_type: a ZipInfo is written STORED unless told otherwise (merge_county_group.py does that; the CIDs
            # are the same either way, the group is about 1.5x larger stored)
            z.writestr(zipfile.ZipInfo("data/" + n, ZIP_TIME), json.dumps(files[n]), compress_type=zipfile.ZIP_DEFLATED)
    if mode == "consume":  # disk: the inputs of this property are no longer needed (all are re-creatable)
        os.remove(os.path.join(H, "bcad", "props", shard(i), i + ".zip"))
        if tax_valid:
            os.remove(os.path.join(tax_dir, shard(i), i + ".zip"))
        if pc:
            os.remove(os.path.join(pub, "props", pc + ".zip"))
    return st


def main(pub, keep_path, gap_path, out, report_path, workers=16, mode="write", ids_path=None, only_path=None,
         tax_dir=os.path.join(H, "tax-office", "props")):
    keep = json.load(open(keep_path))
    gap = [l.strip() for l in open(gap_path) if l.strip()]
    if ids_path:  # property CID -> BCAD Property ID, as the rebuild wrote it (pub-ids.json)
        every = json.load(open(ids_path))
        ids = {pc: str(every[pc]) for pc in keep}
    else:
        ids = {}  # property CID -> BCAD Property ID (the rebuilt seed parcel_identifier)
        for pc in keep:
            with zipfile.ZipFile(os.path.join(pub, "props", pc + ".zip")) as z:
                ids[pc] = str(json.loads(z.read("data/parcel.json"))["parcel_identifier"])
    if len(set(ids.values())) != len(ids):
        raise RuntimeError("two kept properties share one BCAD Property ID")
    if set(ids.values()) & set(gap):
        raise RuntimeError("a gap account is also a kept published property")
    if only_path:
        only = {l.strip() for l in open(only_path) if l.strip()}
        keep = [pc for pc in keep if ids[pc] in only]
        gap = [i for i in gap if i in only]
        if len(keep) + len(gap) != len(only):
            raise RuntimeError(f"--only: {len(only) - len(keep) - len(gap)} accounts are neither kept nor gap")
    os.makedirs(out, exist_ok=True)
    if mode != "check":
        for f in os.listdir(out):
            os.remove(os.path.join(out, f))
    b, t = ledger("bcad"), ledger("tax-office")
    rep = collections.Counter()
    rep_lists = {"kept_published_record": {}, "gap_not_added": {}}
    jobs = []
    for pc in keep:
        i = ids[pc]
        if b.get(i) != "valid":
            if mode != "check":  # a copy when the group is on another file system (the chunked run: /dev/shm)
                src, dst = os.path.join(pub, "props", pc + ".zip"), os.path.join(out, f"{i}.zip")
                try:
                    os.link(src, dst)
                except OSError:
                    shutil.copyfile(src, dst)
            rep_lists["kept_published_record"][i] = f"BCAD conversion {b.get(i) or 'missing (not captured)'}"
            continue
        jobs.append((i, pc, pub, out, t.get(i) == "valid", mode, tax_dir))
    for i in gap:
        if b.get(i) != "valid":
            rep_lists["gap_not_added"][i] = f"BCAD conversion {b.get(i) or 'missing (not captured)'}"
            continue
        jobs.append((i, None, pub, out, t.get(i) == "valid", mode, tax_dir))
    kinds = {j[0]: ("kept" if j[1] else "gap") for j in jobs}
    with cf.ProcessPoolExecutor(workers) as ex:
        for j, st in zip(jobs, ex.map(one, jobs, chunksize=500)):
            k = kinds[j[0]]
            rep[f"{k}_bcad_record"] += 1
            for key, v in st.items():
                rep[f"{k}_{key}"] += v
    rep = dict(sorted(rep.items()))
    rep["kept_published_record_count"] = len(rep_lists["kept_published_record"])
    rep["gap_not_added_count"] = len(rep_lists["gap_not_added"])
    rep["output_properties"] = len(os.listdir(out)) if mode != "check" else rep.get("kept_bcad_record", 0) + rep.get("gap_bcad_record", 0) + rep["kept_published_record_count"]
    rep["expected_output"] = len(keep) + len(gap) - rep["gap_not_added_count"]
    if rep["output_properties"] != rep["expected_output"]:
        raise RuntimeError(f"output {rep['output_properties']} != expected {rep['expected_output']}")
    json.dump({**rep, **rep_lists}, open(report_path, "w"), indent=1)
    print(json.dumps(rep))


if __name__ == "__main__":
    a = sys.argv[1:]
    w = int(a[a.index("--workers") + 1]) if "--workers" in a else 16
    m = "check" if "--check" in a else "consume" if "--consume" in a else "write"
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    main(*a[:5], workers=w, mode=m, ids_path=opt("--ids"), only_path=opt("--only"),
         **({"tax_dir": opt("--tax")} if opt("--tax") else {}))
