#!/usr/bin/env python3
"""Build one Elephant CLI 2 transform input ZIP per linked BCAD parcel.

Each ZIP:
  parcel.json             the parcel record of the published TX/bexar county group
  address.json            the seed address of that group (address_has_parcel.from)
  captures.json           {"captures": [{"name", "path"}]}
  captures/permits.json   the parcel's linked raw permit records (source order)
  captures/property.json  the published county-group property record

Reusing the published seed and property records byte for byte keeps the permit
group on the same property CID as TX/bexar/county and the published San
Antonio permits (the same choice the published property_improvement group made).
A linked Property ID that is not in the published county group (the approved
BCAD-roll gap) is reported and skipped: its seed comes from the county seed
stage, not from this track.

Inputs: linked.jsonl from link_bcad.py and the county-group Parquet tables
(`elephant-cli export-tables` output of the published county CAR):
parcel, address, address_has_parcel, property.
"""
import argparse
import json
import os
import sys
import zipfile

import pyarrow.parquet as pq

META = ("cid", "property_cid", "data_group_cid")


def record(row):
    rec = {k: v for k, v in row.items() if v is not None and k not in META}
    if isinstance(rec.get("source_http_request"), str):
        rec["source_http_request"] = json.loads(rec["source_http_request"])
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--linked", required=True)
    ap.add_argument("--county-tables", required=True, help="dir with parcel/address/address_has_parcel/property .parquet")
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    linked = [json.loads(l) for l in open(a.linked)]
    ids = sorted({r["bcad"]["prop_id"] for r in linked})
    flt = [("request_identifier", "in", ids)]
    T = lambda n, **k: pq.read_table(os.path.join(a.county_tables, f"{n}.parquet"), **k).to_pylist()
    parcels = {r["request_identifier"]: r for r in T("parcel", filters=flt)}
    props = {r["request_identifier"]: r for r in T("property", filters=flt)}
    addresses = {r["cid"]: r for r in T("address", filters=flt)}
    pcids = {r["cid"] for r in parcels.values()}
    ahp = {r["to_cid"]: r["from_cid"] for r in pq.read_table(
        os.path.join(a.county_tables, "address_has_parcel.parquet"), columns=["from_cid", "to_cid"],
        filters=[("to_cid", "in", sorted(pcids))]).to_pylist()}
    os.makedirs(a.out_dir, exist_ok=True)
    report = {"parcels": 0, "permits": 0, "skipped_not_in_county_group": []}
    for pid in ids:
        if pid not in parcels or pid not in props:
            report["skipped_not_in_county_group"].append(pid)
            continue
        parcel = parcels[pid]
        seed_addr = addresses.get(ahp.get(parcel["cid"]))
        if not seed_addr:
            report["skipped_not_in_county_group"].append(pid)
            continue
        permits = [r for r in linked if r["bcad"]["prop_id"] == pid]
        permits.sort(key=lambda r: (r["source"], r["jurisdiction"], r["source_record_id"]))
        path = os.path.join(a.out_dir, f"{pid}.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("parcel.json", json.dumps(record(parcel), indent=1))
            z.writestr("address.json", json.dumps(record(seed_addr), indent=1))
            z.writestr("captures.json", json.dumps({"captures": [
                {"name": "permits", "path": "captures/permits.json"},
                {"name": "property", "path": "captures/property.json"}]}))
            z.writestr("captures/permits.json", json.dumps(permits, indent=1, sort_keys=True))
            z.writestr("captures/property.json", json.dumps(record(props[pid]), indent=1))
        report["parcels"] += 1
        report["permits"] += len(permits)
        report.setdefault("expected_property_cid", {})[pid] = parcel["property_cid"]
    json.dump(report, open(os.path.join(a.out_dir, "build-report.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != "expected_property_cid"}))


if __name__ == "__main__":
    sys.exit(main())
