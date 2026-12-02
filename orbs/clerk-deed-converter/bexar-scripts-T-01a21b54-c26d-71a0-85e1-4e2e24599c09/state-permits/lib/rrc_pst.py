#!/usr/bin/env python3
"""Measure two state sources for Bexar as property-improvement candidates: RRC drilling permits (daf804 permit
master + RRC Bexar well layer for coordinates) and TCEQ PST registrations (PARIS facility, UST, AST and
construction-notification extracts; TCEQ PST GIS points for coordinates).

Link: a record with coordinates links to the BCAD parcel whose polygon contains the point; a record without
coordinates links by situs address (linkcore.Situs). Kept: records with an install, permit-issue or approval date.
First-permit properties: linked properties not in the published property_improvement group (#202 parcel table).

Usage: rrc_pst.py <raw_dir> <situs.csv.gz> <parcel_index.parquet> <bcad_names_dir> <pi_parcel.parquet> <out_dir>
"""
import collections, csv, gzip, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import linkcore as LC  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402
import shapefile  # noqa: E402

RAW, SITUS, PIDX, NAMES, PI, OUT = sys.argv[1:7]
os.makedirs(OUT, exist_ok=True)
random.seed(202)
NOT_COUNTED = LC.NOT_COUNTED


def ymd(s):
    """YYYYMMDD (RRC) -> ISO date, or None."""
    return f"{s[:4]}-{s[4:6]}-{s[6:]}" if re.fullmatch(r"(19|20)\d{6}", s or "") and s[4:6] != "00" and s[6:] != "00" else None


def mdy(s):
    """MM/DD/YYYY (TCEQ) -> ISO date, or None."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/((?:19|20)\d{2})", (s or "").strip())
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


def cut(line, a, b):
    """1-based inclusive columns, as the record layouts give them."""
    return line[a - 1:b].strip()


# ---------------- RRC
def rrc_records():
    wells = {}
    for rec in shapefile.Reader(os.path.join(RAW, "rrc/well029/well029s")).iterRecords():
        wells.setdefault(rec["API"], []).append((rec["LONG83"], rec["LAT83"]))
    by = {}
    for line in gzip.open(os.path.join(RAW, "rrc/daf804.txt.gz"), "rt", encoding="latin-1"):
        if line[:2] != "02" or cut(line, 12, 14) != "029":
            continue
        r = {"permit_no": cut(line, 3, 9).lstrip("0"), "seq": int(cut(line, 10, 11) or 0), "lease": cut(line, 15, 46),
             "well_no": cut(line, 49, 54), "operator_no": cut(line, 60, 65), "type_app": cut(line, 66, 67),
             "received": ymd(cut(line, 122, 129)), "issued": ymd(cut(line, 130, 137)), "spud": ymd(cut(line, 154, 161)),
             "cancelled": ymd(cut(line, 187, 194)), "cancel_reason": cut(line, 195, 224), "api": cut(line, 503, 510)}
        # One row per permit: the lowest sequence number is the latest amendment (they count down from 99).
        if r["permit_no"] not in by or r["seq"] < by[r["permit_no"]]["seq"]:
            by[r["permit_no"]] = r
    for r in by.values():
        pts = sorted(set(wells.get(r["api"], []))) if r["api"].strip("0") else []
        r["coords"] = pts[0] if len(pts) == 1 else None
        r["coord_note"] = "one-surface-location" if len(pts) == 1 else ("no-well-location" if not pts else "several-surface-locations")
        r["date"] = r["issued"]
        r["names"] = [r["lease"]]
        r["id"] = f"RRC-W1-{r['permit_no']}"
    return list(by.values())


# ---------------- TCEQ PST
def lines(name):
    return open(os.path.join(RAW, "pst", name), encoding="latin-1", newline="").read().splitlines()


def pst_records():
    fac = {}
    for l in lines("pst_fac.txt"):
        if cut(l, 553, 587).upper() != "BEXAR":
            continue
        fac[cut(l, 1, 8)] = {"fac_pk": cut(l, 1, 8), "fac_id": cut(l, 24, 29).lstrip("0"), "name": cut(l, 30, 89),
                             "type": cut(l, 90, 119), "status": cut(l, 130, 159), "begin": mdy(cut(l, 120, 129)),
                             "addr": cut(l, 171, 220), "city": cut(l, 221, 250), "zip": cut(l, 253, 257)}
    gis = {}
    for a in json.load(open(os.path.join(RAW, "pstgis/bexar-env.json"))):
        if a.get("FAC_ID") and a.get("lat_dd") and a.get("long_dd"):
            gis.setdefault(str(a["FAC_ID"]), set()).add((a["long_dd"], a["lat_dd"]))
    recs = []
    for kind, fname, inst, reg, st in (("UST", "pst_ust.txt", (35, 44), (45, 54), (63, 92)),
                                       ("AST", "pst_ast.txt", (34, 43), (44, 53), (54, 83))):
        for l in lines(fname):
            f = fac.get(cut(l, 9, 16))
            if not f:
                continue
            recs.append({"kind": kind, "id": f"PST-{kind}-{cut(l, 1, 8)}", "fac": f, "tank_id": cut(l, 23, 32),
                         "install": mdy(cut(l, *inst)), "registered": mdy(cut(l, *reg)), "status": cut(l, *st)})
    flags = ["UST Improvement", "UST Installation", "UST Removal", "UST Repair", "UST Return to Service",
             "UST Replacement", "UST Abandonment", "UST Stage I", "AST Installation", "AST Stage I"]
    for l in lines("pst_const_notif.txt"):
        f = fac.get(cut(l, 9, 16))
        if not f:
            continue
        recs.append({"kind": "NOC", "id": f"PST-NOC-{cut(l, 1, 8)}", "fac": f, "received": mdy(cut(l, 23, 32)),
                     "scheduled": mdy(cut(l, 33, 42)), "work": [n for i, n in enumerate(flags) if l[42 + i:43 + i] == "Y"],
                     "desc": cut(l, 594, 843)})
    for r in recs:
        f = r["fac"]
        pts = sorted(gis.get(f["fac_id"], ()))
        r["coords"] = pts[0] if len(pts) == 1 else None
        r["coord_note"] = "tceq-gis-point" if len(pts) == 1 else ("no-gis-point" if not pts else "several-gis-points")
        # Kept date: tank installation, else the construction notification's scheduled or received date.
        r["date"] = r.get("install") or r.get("scheduled") or r.get("received")
        r["names"] = [f["name"]]
    return recs, fac


# ---------------- linking
def main():
    rrc = rrc_records()
    pst, fac = pst_records()
    allpts = [r["coords"] for r in rrc + pst if r["coords"]]
    x0, x1 = min(p[0] for p in allpts) - 0.01, max(p[0] for p in allpts) + 0.01
    y0, y1 = min(p[1] for p in allpts) - 0.01, max(p[1] for p in allpts) + 0.01
    geo = LC.Parcels(PIDX, (x0, y0, x1, y1))
    JUR, ids, in_parcel = geo.jurisdiction, geo.ids, geo.in_parcel
    situs = LC.Situs(SITUS)
    names = LC.load_names(NAMES)
    published = set(pq.read_table(PI, columns=["parcel_identifier"]).column(0).to_pylist())

    def link(r):
        if r["coords"]:
            pid, miss = in_parcel(r["coords"])
            return (pid, "point-in-parcel" if pid else None, miss)
        a = r["fac"] if "fac" in r else None
        if not a:
            return (None, None, r["coord_note"])  # RRC has no situs address to fall back to
        res, miss = situs.link(a["addr"], a["zip"])
        return (res[0], res[1], None) if res else (None, None, miss)

    report = {}
    samples = {}
    for src, recs in (("rrc_drilling_permits", rrc), ("tceq_pst", pst)):
        kept = [r for r in recs if r["date"]]
        st = collections.Counter()
        links = []
        for r in kept:
            pid, how, miss = link(r)
            r["prop_id"], r["how"], r["miss"] = pid, how, miss
            st[how or f"unlinked:{miss}"] += 1
            if pid:
                links.append(r)
            # Cross-check for PST: where a GIS point and an address both exist, do they name the same parcel?
            if src == "tceq_pst" and r["coords"]:
                res, _ = situs.link(r["fac"]["addr"], r["fac"]["zip"])
                r["addr_pid"] = res[0] if res else None
        rep = LC.summarize(recs, kept, links, st, published, JUR, names, ids)
        if src == "rrc_drilling_permits":
            rep["permits_bexar"] = len(recs)
            rep["coord_note"] = dict(collections.Counter(r["coord_note"] for r in recs))
            rep["type_app"] = dict(collections.Counter(r["type_app"] for r in kept).most_common())
            rep["cancelled_with_date"] = sum(1 for r in kept if r["cancelled"])
            rep["spud_reported"] = sum(1 for r in kept if r["spud"])
        else:
            rep["facilities_bexar"] = len(fac)
            rep["by_kind"] = {k: {"records": sum(1 for r in recs if r["kind"] == k), "with_date": sum(1 for r in kept if r["kind"] == k),
                                  "linked": sum(1 for r in links if r["kind"] == k)} for k in ("UST", "AST", "NOC")}
            both = [r for r in kept if r["coords"] and r.get("addr_pid") and r["prop_id"]]
            rep["gis_vs_address_same_parcel"] = {"n": len(both), "same": sum(1 for r in both if r["addr_pid"] == r["prop_id"])}
            rep["facility_types_linked"] = dict(collections.Counter(r["fac"]["type"] for r in links).most_common(12))
        report[src] = rep
        # 15 links per source for hand review, one per facility/permit.
        uniq = list({(r.get("fac") or {}).get("fac_pk") or r["id"]: r for r in links}.values())
        samples[src] = random.sample(uniq, min(15, len(uniq)))
        with gzip.open(os.path.join(OUT, f"{src}-links.jsonl.gz"), "wt") as f:
            for r in links:
                f.write(json.dumps({k: v for k, v in r.items() if k != "addr_pid"}, default=str) + "\n")
    with open(os.path.join(OUT, "review30.jsonl"), "w") as f:
        for src, rs in samples.items():
            for r in rs:
                f.write(json.dumps({"source": src, "id": r["id"], "prop_id": r["prop_id"], "how": r["how"],
                                    "record": {k: v for k, v in r.items() if k not in ("names",)},
                                    "bcad_situs": situs.addr.get(r["prop_id"]), "jurisdiction": JUR.get(r["prop_id"]),
                                    "published_permit": r["prop_id"] in published}, default=str) + "\n")
    json.dump(report, open(os.path.join(OUT, "rrc-pst-report.json"), "w"), indent=1)
    print(json.dumps(report, indent=1))


main()
