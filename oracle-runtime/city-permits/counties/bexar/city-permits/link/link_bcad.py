#!/usr/bin/env python3
"""Link raw permit records to a BCAD Property ID, or leave them unlinked.

Evidence source: BCAD parcels on the county GIS
(https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0, fields PropID,
AcctNumb = Geo ID, Situs). Rules, in order, by what the source itself prints:

  prop_id   (Universal City SmartGov, Balcones Heights Cloudpermit)
            PropID must exist AND its Situs must agree with the printed address
            (house number + street core). Universal City straddles Guadalupe
            County: a numeric id with no BCAD parcel, or one whose situs
            disagrees, is a Guadalupe CAD id and stays unlinked.
  geo_id    (Converse SmartGov) AcctNumb exact, Situs must agree.
  point     (Bexar SWQ layer) the one parcel polygon containing the point.
  situs     (Leon Valley PDFs, fallback) exactly one parcel whose Situs has the
            same house number, street core and (when printed) ZIP.

Anything else stays unlinked with a reason. Name, phone and owner data are
never used. Lookups are batched (IN lists) and run with one worker.

Output: linked.jsonl (record + bcad match evidence), unlinked.jsonl, lookups.jsonl
(every GIS request with its response digest).
"""
import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request

GIS = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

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


class Gis:
    def __init__(self, log, pause):
        self.log, self.pause = log, pause

    def query(self, **params):
        q = {"outFields": "PropID,AcctNumb,Situs", "returnGeometry": "false", "f": "json", **params}
        url = GIS + "?" + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        for attempt in range(3):
            try:
                t0 = time.time()
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = r.read()
                data = json.loads(body)
                if "error" in data:
                    raise RuntimeError(json.dumps(data["error"]))
                self.log.write(json.dumps({"request": {"method": "GET", "url": GIS, "multiValueQueryString": {k: [str(v)] for k, v in q.items()}},
                                           "status": 200, "sha256": hashlib.sha256(body).hexdigest(),
                                           "features": len(data.get("features", [])), "ms": round((time.time() - t0) * 1000)}) + "\n")
                time.sleep(self.pause)
                return [f["attributes"] for f in data.get("features", [])]
            except Exception as e:  # retry transient errors, then fail loudly
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))


def fmt(a):
    return {"prop_id": str(int(a["PropID"])), "geo_id": a.get("AcctNumb"), "situs": re.sub(r"\s+", " ", a.get("Situs") or "").strip()}


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--leon-valley-per-pdf", type=int, default=0, help="sample: link only N rows per PDF (0 = all)")
    ap.add_argument("--pause", type=float, default=0.3)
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
    log = open(f"{a.out_dir}/lookups.jsonl", "w")
    gis = Gis(log, a.pause)
    by_prop, by_geo = {}, {}
    pids = sorted({r["link_keys"]["prop_id"] for r in recs if "prop_id" in r["link_keys"]})
    for c in chunks(pids, 50):
        for at in gis.query(where="PropID IN (%s)" % ",".join(str(int(p)) for p in c)):
            by_prop.setdefault(str(int(at["PropID"])), []).append(fmt(at))
    gids = sorted({r["link_keys"]["geo_id"] for r in recs if "geo_id" in r["link_keys"]})
    for c in chunks(gids, 50):
        for at in gis.query(where="AcctNumb IN (%s)" % ",".join("'%s'" % g for g in c)):
            by_geo.setdefault(at["AcctNumb"], []).append(fmt(at))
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
            hits = by_prop.get(str(int(k["prop_id"])), [])
            hits = list({h["prop_id"]: h for h in hits}.values())
            if not hits:
                emit(r, reason="prop_id_not_in_bcad"); continue
            if len(hits) == 1 and same_street(printed, hits[0]["situs"]):
                emit(r, {**hits[0], "basis": "prop_id+situs"}); continue
            emit(r, reason="prop_id_situs_mismatch"); continue
        if "geo_id" in k:
            hits = list({h["prop_id"]: h for h in by_geo.get(k["geo_id"], [])}.values())
            if len(hits) == 1 and same_street(printed, hits[0]["situs"]):
                emit(r, {**hits[0], "basis": "geo_id+situs"}); continue
            emit(r, reason="geo_id_not_in_bcad" if not hits else ("geo_id_ambiguous" if len(hits) > 1 else "geo_id_situs_mismatch")); continue
        if "point" in k:
            x, y = k["point"]
            hits = gis.query(geometry=f"{x},{y}", geometryType="esriGeometryPoint", inSR="4326",
                             spatialRel="esriSpatialRelIntersects")
            hits = list({str(int(h["PropID"])): fmt(h) for h in hits if h.get("PropID") and h["PropID"] > 0}.values())
            if len(hits) == 1:
                emit(r, {**hits[0], "basis": "point_in_parcel"}); continue
            emit(r, reason="point_no_parcel" if not hits else "point_multiple_parcels"); continue
        sk = street_key(printed)
        if not sk:
            emit(r, reason="address_unparseable"); continue
        like = f"{sk['number']} {sk['core'].split()[0]}%".replace("'", "''")
        hits = [fmt(h) for h in gis.query(where=f"Situs LIKE '{like}'") if h.get("PropID") and h["PropID"] > 0]
        hits = list({h["prop_id"]: h for h in hits if same_street(printed, h["situs"])}.values())
        if len(hits) == 1:
            emit(r, {**hits[0], "basis": "situs"}); continue
        emit(r, reason="address_no_bcad_match" if not hits else "address_ambiguous")
    print(json.dumps(dict(sorted(stats.items())), indent=1))


if __name__ == "__main__":
    sys.exit(main())
