#!/usr/bin/env python3
"""Measure Trinity Glen Rose GCD (north Bexar) well permits as property-improvement records.

Source: the district's public well layer (Halff, TGRGCD_PROD_PUBLIC/MapServer/0, "All Wells"), paged JSON in <raw_dir>.
The district permits well drilling, modification and plugging (Ch. 36; created 2001, regulates wells completed after
2002-09-01). Kept, one record per permitted work:
  - drill: CompletionDate (else DrillingStartDate) on or after 2002-09-01, not an existing-well registration,
    ownership transfer or permit amendment;
  - plug: PluggingDate on or after 2002-09-01.
Link: well point inside one BCAD parcel; the district's ParcelId and the situs address are cross-checks.
Overlap with TWDB: a drill record whose StateWellReport is a published TWDB well report (request_identifier
TWDB-<tracking no.> in #202's property_improvement table).

Usage: tgr_wells.py <raw_dir> <situs.csv.gz> <parcel_index.parquet> <bcad_names_dir> <pi_parcel.parquet>
       <pi_property_improvement.parquet> <out_dir>
"""
import collections, datetime, glob, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import linkcore as LC  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

RAW, SITUS, PIDX, NAMES, PI, PI_REC, OUT = sys.argv[1:8]
os.makedirs(OUT, exist_ok=True)
random.seed(202)
ERA = "2002-09-01"
NOT_PERMITTED = {"Registration-Existing", "Ownership Transfer", "Permit Amendment"}


def day(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).date().isoformat() if ms else None


wells = [f["attributes"] for p in sorted(glob.glob(os.path.join(RAW, "p*.json"))) for f in json.load(open(p))["features"]]
twdb = {r.split("-", 1)[1] for r in pq.read_table(PI_REC, columns=["request_identifier"]).column(0).to_pylist()
        if r and r.startswith("TWDB-")}
recs = []
for w in wells:
    if w["County"] != "Bexar":
        continue
    app = (w["ApplicationType"] or "").strip()
    base = {"well_id": w["Id"], "district_id": w["DistrictId"], "app_type": app, "well_status": w["WellStatus"],
            "well_use": w["WellUse"], "address": w["Address"], "district_parcel": w["ParcelId"], "owner": w["Owner"],
            "state_well_report": w["StateWellReport"], "plugging_report": w["PluggingReport"], "driller": w["Driller"],
            "coords": (w["Longitude"], w["Latitude"]) if w["Latitude"] and w["Longitude"] else None,
            "names": [w["Owner"] or "", w["LandOwner"] or ""]}
    drilled = day(w["CompletionDate"]) or day(w["DrillingStartDate"])
    recs.append(dict(base, id=f"TGR-DRILL-{w['DistrictId'] or w['Id']}", work="drill",
                     date=drilled if drilled and drilled >= ERA and app not in NOT_PERMITTED else None,
                     completed=bool(w["CompletionDate"]), raw_date=drilled))
    if w["PluggingDate"]:
        plugged = day(w["PluggingDate"])
        recs.append(dict(base, id=f"TGR-PLUG-{w['DistrictId'] or w['Id']}", work="plug",
                         date=plugged if plugged >= ERA else None, completed=True, raw_date=plugged))

xs = [r["coords"] for r in recs if r["coords"]]
geo = LC.Parcels(PIDX, (min(x for x, _ in xs) - .01, min(y for _, y in xs) - .01, max(x for x, _ in xs) + .01, max(y for _, y in xs) + .01))
situs = LC.Situs(SITUS)
names = LC.load_names(NAMES)
published = set(pq.read_table(PI, columns=["parcel_identifier"]).column(0).to_pylist())
kept = [r for r in recs if r["date"]]
st, links = collections.Counter(), []
for r in kept:
    pid, miss = geo.in_parcel(r["coords"]) if r["coords"] else (None, "no-coordinates")
    r["prop_id"], r["how"] = pid, "point-in-parcel" if pid else None
    st[r["how"] or f"unlinked:{miss}"] += 1
    if pid:
        links.append(r)
        res, _ = situs.link(r["address"] or "", None)
        r["addr_pid"] = res[0] if res else None
    r["in_twdb"] = r["work"] == "drill" and r["state_well_report"] is not None and str(r["state_well_report"]) in twdb

rep = LC.summarize(recs, kept, links, st, published, geo.jurisdiction, names, geo.ids)
rep["bexar_wells"] = sum(1 for w in wells if w["County"] == "Bexar")
rep["by_work"] = {k: {"records": sum(1 for r in recs if r["work"] == k), "kept": sum(1 for r in kept if r["work"] == k),
                      "linked": sum(1 for r in links if r["work"] == k)} for k in ("drill", "plug")}
rep["dropped_pre_district_or_registration"] = sum(1 for r in recs if r["raw_date"] and not r["date"])
rep["dropped_no_date"] = sum(1 for r in recs if not r["raw_date"])
dp = [r for r in links if r["district_parcel"]]
rep["district_parcel_agrees"] = {"n": len(dp), "same": sum(1 for r in dp if str(r["district_parcel"]) == r["prop_id"])}
ad = [r for r in links if r.get("addr_pid")]
rep["situs_address_agrees"] = {"n": len(ad), "same": sum(1 for r in ad if r["addr_pid"] == r["prop_id"])}
new = [r for r in links if not r["in_twdb"]]
rep["twdb_overlap"] = {"drill_links_with_state_well_report": sum(1 for r in links if r["work"] == "drill" and r["state_well_report"]),
                       "drill_links_already_in_twdb": sum(1 for r in links if r["in_twdb"]),
                       "links_not_in_twdb": len(new)}
newprops = {r["prop_id"] for r in new} - published
rep["first_permit_properties_excluding_twdb_duplicates"] = {
    "all": len(newprops), "counted": len({p for p in newprops if geo.jurisdiction.get(p) not in LC.NOT_COUNTED})}
json.dump(rep, open(os.path.join(OUT, "tgr-report.json"), "w"), indent=1)
with open(os.path.join(OUT, "tgr-links.jsonl"), "w") as f:
    for r in links:
        f.write(json.dumps(r) + "\n")
with open(os.path.join(OUT, "tgr-review15.jsonl"), "w") as f:
    for r in random.sample(links, min(15, len(links))):
        f.write(json.dumps(dict(r, situs=situs.addr.get(r["prop_id"]), jurisdiction=geo.jurisdiction.get(r["prop_id"]),
                                published_permit=r["prop_id"] in published)) + "\n")
print(json.dumps(rep, indent=1))
