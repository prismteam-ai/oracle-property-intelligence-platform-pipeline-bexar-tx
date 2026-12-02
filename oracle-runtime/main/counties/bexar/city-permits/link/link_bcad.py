#!/usr/bin/env python3
"""Link raw permit records to a BCAD Property ID, or leave them unlinked.

Evidence source: a local, read-only copy of the published Atlas TX/bexar/county tables
(`--atlas-tables`: county_address, county_address_has_parcel, county_parcel Parquet, fetched
by part CID; see counties/bexar/common/atlas_index.py). Each BCAD Property ID carries the
published situs, which is the county GIS `Situs` the group was built from. No map (GIS)
query is made. Rules, in order, by what the source itself prints:

  prop_id   (Universal City SmartGov, Balcones Heights Cloudpermit)
            PropID must exist AND its Situs must agree with the printed address
            (house number + street core). Universal City straddles Guadalupe
            County: a numeric id with no BCAD parcel, or one whose situs
            disagrees, is a Guadalupe CAD id and stays unlinked.
  geo_id    (Converse SmartGov) the published tables carry no Geo ID, so the printed situs
            must name exactly one parcel (the situs rule below); the printed Geo ID is
            kept in the record as evidence.
  point     (Bexar SWQ layer) never linked: operator default 2026-11-26 keeps county
            storm-water permits unlinked (they usually cover a whole development).
  situs     (Leon Valley PDFs, fallback) exactly one parcel whose Situs has the
            same house number, street core and (when printed) ZIP.

Anything else stays unlinked with a reason. Name, phone and owner data are
never used.

Output: linked.jsonl (record + bcad match evidence), unlinked.jsonl, lookups.jsonl
(the Atlas tables the index was built from, with their sha256).
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "common"))
from atlas_index import TABLES, AtlasIndex  # noqa: E402

SUFFIX = {"DR", "DRIVE", "RD", "ROAD", "ST", "STREET", "LN", "LANE", "AVE", "AVENUE", "BLVD", "CT",
          "COURT", "CIR", "CIRCLE", "PL", "PLACE", "PASS", "TRL", "TRAIL", "WAY", "PKWY", "HWY", "LOOP",
          "BND", "BEND", "CV", "COVE", "PT", "POINT", "RDG", "RIDGE", "XING", "PATH", "TER", "TERRACE",
          "SQ", "HL", "HILL", "VW", "VIEW", "GLN", "GLEN", "CRK", "CREEK", "FRG", "FORGE", "BLF", "BLUFF",
          "CRST", "CREST", "BAY", "RUN", "WALK", "ROW", "TRCE", "TRACE", "PARK", "PLZ", "PLAZA"}
UNIT = re.compile(r"\s*(#|\bSUITE\b|\bSTE\b|\bUNIT\b|\bOFFICE\b|\bBLDG\b|\bAPT\b).*$")


def street_key(text):
    """(house number, street core words, zip) from a printed address."""
    if not text:
        return None
    t = text.upper().replace("\r", " ").replace("\n", " ")
    zipm = re.search(r"\b(\d{5})(?:-\d{4})?\s*$", t)
    zip5 = zipm.group(1) if zipm else None
    first = t.split(",")[0]
    first = UNIT.sub("", first)
    first = re.sub(r"[^A-Z0-9 ]", " ", first)
    toks = first.split()
    if len(toks) < 2 or not re.fullmatch(r"\d+[A-Z]?", toks[0]):
        return None
    num, words = toks[0], toks[1:]
    # strip trailing city words that some sources run into the street (no comma)
    for city in (["BALCONES", "HEIGHTS"], ["SAN", "ANTONIO"], ["LEON", "VALLEY"], ["UNIVERSAL", "CITY"], ["CONVERSE"]):
        if words[-len(city):] == city and len(words) > len(city):
            words = words[:-len(city)]
    while len(words) > 1 and words[-1] in SUFFIX:
        words = words[:-1]
    return {"number": num, "core": " ".join(words), "zip": zip5}


def same_street(printed, situs):
    a, b = street_key(printed), street_key(situs)
    if not a or not b:
        return False
    if a["number"] != b["number"] or a["core"] != b["core"]:
        return False
    return not (a["zip"] and b["zip"] and a["zip"] != b["zip"])


def file_digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--leon-valley-per-pdf", type=int, default=0, help="sample: link only N rows per PDF (0 = all)")
    ap.add_argument("--atlas-tables", required=True, help="dir with the published county Parquet tables")
    a = ap.parse_args()
    recs = [json.loads(l) for l in open(a.records)]
    if a.leon_valley_per_pdf:
        keep, seen = [], {}
        for r in recs:
            if r["source"] == "leon-valley-pdf":
                k = r["capture_name"]
                # spread across the PDF: every k-th row
                seen[k] = seen.get(k, 0) + 1
                total = sum(1 for x in recs if x.get("capture_name") == k)
                step = max(1, total // a.leon_valley_per_pdf)
                if (seen[k] - 1) % step or (seen[k] - 1) // step >= a.leon_valley_per_pdf:
                    continue
            keep.append(r)
        recs = keep
    with open(f"{a.out_dir}/lookups.jsonl", "w") as log:
        for t in TABLES:
            p = os.path.join(a.atlas_tables, t + ".parquet")
            log.write(json.dumps({"atlas_table": t, "path": p, "sha256": file_digest(p)}) + "\n")
    idx = AtlasIndex(a.atlas_tables)
    linked, unlinked = open(f"{a.out_dir}/linked.jsonl", "w"), open(f"{a.out_dir}/unlinked.jsonl", "w")
    stats = {}

    def emit(r, match=None, reason=None):
        key = (r["source"], r["jurisdiction"], "linked" if match else reason)
        stats["|".join(key)] = stats.get("|".join(key), 0) + 1
        if match:
            linked.write(json.dumps({**r, "bcad": match}, sort_keys=True) + "\n")
        else:
            unlinked.write(json.dumps({**r, "unlinked_reason": reason}, sort_keys=True) + "\n")

    for r in recs:
        k = r["link_keys"]
        printed = k.get("situs")
        if r["jurisdiction"] == "universal-city" and k.get("situs_city_line"):
            printed = f'{printed}, {k["situs_city_line"]}'
        if "prop_id" in k:
            hits = idx.by_prop_id(k["prop_id"])
            hits = list({h["prop_id"]: h for h in hits}.values())
            if not hits:
                emit(r, reason="prop_id_not_in_bcad"); continue
            if len(hits) == 1 and same_street(printed, hits[0]["situs"]):
                emit(r, {**hits[0], "basis": "prop_id+situs"}); continue
            emit(r, reason="prop_id_situs_mismatch"); continue
        if "point" in k:
            emit(r, reason="swq_unlinked_operator_default"); continue
        sk = street_key(printed)
        if not sk:
            emit(r, reason="address_unparseable"); continue
        hits = idx.situs_candidates(sk["number"], sk["core"].split()[0])
        hits = list({h["prop_id"]: h for h in hits if same_street(printed, h["situs"])}.values())
        if len(hits) == 1:
            basis = "situs (printed geo_id %s kept as evidence)" % k["geo_id"] if "geo_id" in k else "situs"
            emit(r, {**hits[0], "basis": basis}); continue
        emit(r, reason="address_no_bcad_match" if not hits else "address_ambiguous")
    print(json.dumps(dict(sorted(stats.items())), indent=1))


if __name__ == "__main__":
    sys.exit(main())
