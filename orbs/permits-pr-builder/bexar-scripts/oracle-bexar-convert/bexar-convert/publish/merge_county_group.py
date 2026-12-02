#!/usr/bin/env python3
"""Build the TX/bexar County group directory for the early County publish (dry run): one ZIP per property.

  kept published   every published property in <keep.json> (property CIDs), rebuilt unchanged and CID-checked by
                   rebuild_published_county.py: hard links, never rewritten
  gap              every BCAD account in <gap ids file> whose BCAD conversion is `valid`: the converted BCAD output
                   (BCAD's property record, decisions.md 2026-11-26), plus the Tax Office's 2003-2020 Tax records
                   of that account when its Tax Office conversion is `valid` (tax_<year>.json and
                   relationship_property_tax_<year>.json added, and listed under property_has_tax in the County
                   root). The Tax Office output must carry the same seed (parcel.json and address.json byte-equal
                   in content), else the run stops.
Nothing else is added. Properties not kept (junk, retired, held) are simply absent.

Usage: merge_county_group.py <published-rebuilt-dir> <keep.json> <gap-ids.txt> <out-group-dir> <report.json>
"""
import json, os, sys, zipfile

H = os.path.expanduser("~/bexar-data/converted")
COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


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


def main(pub, keep_path, gap_path, out, report_path):
    keep = json.load(open(keep_path))
    gap = [l.strip() for l in open(gap_path) if l.strip()]
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    rep = {"kept_published": 0, "gap_added": 0, "gap_with_tax_office": 0, "gap_tax_office_years": 0,
           "gap_not_added": {}}
    for pc in keep:
        os.link(os.path.join(pub, "props", pc + ".zip"), os.path.join(out, pc + ".zip"))
        rep["kept_published"] += 1
    b, t = ledger("bcad"), ledger("tax-office")
    for i in gap:
        if b.get(i) != "valid":
            rep["gap_not_added"][i] = f"BCAD conversion {b.get(i) or 'missing (not captured)'}"
            continue
        files = read_zip(os.path.join(H, "bcad", "props", shard(i), i + ".zip"))
        if t.get(i) == "valid":
            tx = read_zip(os.path.join(H, "tax-office", "props", shard(i), i + ".zip"))
            for f in ("parcel.json", "address.json"):
                if tx[f] != files[f]:
                    raise SystemExit(f"{i}: Tax Office seed {f} differs from BCAD's")
            root = files[f"{COUNTY}.json"]["relationships"]
            links = root.get("property_has_tax") or []
            links = links if isinstance(links, list) else [links]
            years = sorted(int(n[4:8]) for n in tx if n.startswith("tax_") and n[4:8].isdigit())
            for y in years:
                if f"tax_{y}.json" in files:
                    raise SystemExit(f"{i}: tax_{y}.json already in BCAD's output")
                files[f"tax_{y}.json"] = tx[f"tax_{y}.json"]
                files[f"relationship_property_tax_{y}.json"] = tx[f"relationship_property_tax_{y}.json"]
                links.append({"/": f"./relationship_property_tax_{y}.json"})
            if years:
                root["property_has_tax"] = links
                rep["gap_with_tax_office"] += 1
                rep["gap_tax_office_years"] += len(years)
        with zipfile.ZipFile(os.path.join(out, f"g-{i}.zip"), "w", zipfile.ZIP_DEFLATED) as z:
            for n in sorted(files):
                z.writestr(zipfile.ZipInfo("data/" + n, ZIP_TIME), json.dumps(files[n]))
        rep["gap_added"] += 1
    rep["gap_without_tax_office"] = rep["gap_added"] - rep["gap_with_tax_office"]
    rep["output_properties"] = len(os.listdir(out))
    json.dump(rep, open(report_path, "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "gap_not_added"} | {"gap_not_added": len(rep["gap_not_added"])}))


if __name__ == "__main__":
    main(*sys.argv[1:6])
