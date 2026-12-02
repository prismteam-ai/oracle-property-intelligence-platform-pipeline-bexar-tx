#!/usr/bin/env python3
"""Stage the RRC and TCEQ PST links (rrc_pst.py output) as property_improvement lexicon records, as two separate
files. Nothing here publishes or uploads.

PST (tceq_pst-staged.jsonl.gz): construction notifications and tank installations only (a registration on its own
is not staged). improvement_type CommercialConstruction.
  - Notification: improvement_action from its work flags (Replacement > Installation=New > Removal/Abandonment=Remove
    > Repair/Return to Service=Repair > Improvement/Stage I=Alteration; none = Other), application_received_date =
    form received date, improvement_status Permitted (the notice TCEQ requires before tank construction),
    completion_date null.
  - Tank installation: improvement_action New, improvement_status Completed, completion_date = tank install date.
  - flags.date_year_only marks rows whose kept date is 1 January (only the year is known).
RRC (rrc_wellpermit-staged.jsonl.gz): permits that report a spud date only, improvement_type
WellPermit, permit_issue_date = issue date, status Cancelled when RRC cancelled it else Permitted. Approved by
the owner (Utku, 2026-11-27): wells with a spud date only.

FCC ASR (excluded/fcc_asr-pending-owner-decision.jsonl.gz, from fcc_asr.py links): antenna structures with a date
constructed whose point lands inside one parcel. A registration, not a permit: excluded by the owner (2026-11-27).
improvement_type CommercialConstruction, improvement_action New, improvement_status Completed, completion_date =
date constructed, permit_number = ASR registration number; issue/dismantle dates and owner stay in provenance.

TGR GCD (tgr_wellpermit-staged.jsonl.gz, from tgr_wells.py links): district well drilling and plugging permits,
point inside one parcel, leaving out wells already published through TWDB (same state well report). WellPermit;
drill: action New, status Completed with completion_date when the district has a completion date, else Permitted;
plug: action Remove, status Completed, completion_date = plugging date. permit_number = district id.

Each line: prop_id, property_cid, jurisdiction, first_permit (not in #202's property_improvement group), counted
(jurisdiction where first permits are counted), flags, provenance, and property_improvement (the lexicon record,
validated against the pinned class schema).

Usage: stage_rrc_pst.py <rrc_pst_out_dir> <parcel_index.parquet> <pi_parcel.parquet> <class_schema.json> <stage_dir>
       <fcc-asr-links.jsonl> <tgr-links.jsonl>
"""
import collections, gzip, json, os, sys

import jsonschema
import pyarrow.parquet as pq

OUT, PIDX, PI, SCHEMA, STAGE, FCC, TGR = sys.argv[1:8]
os.makedirs(os.path.join(STAGE, "excluded"), exist_ok=True)
NOT_COUNTED = {"San Antonio", "Converse", "Universal City", "Leon Valley", "Balcones Heights",
               "Fort Sam Houston", "Lackland AFB", "Randolph AFB", None, ""}
PST_URL = "https://www.tceq.texas.gov/assets/public/admin/data/docs/{}"
TGR_URL = "https://gisservices.halff.com/ags/rest/services/TGRGCD/TGRGCD_PROD_PUBLIC/MapServer/0/query"
FCC_URL = "https://data.fcc.gov/download/pub/uls/complete/r_tower.zip"
RRC_URL = "https://mft.rrc.texas.gov/link/e99fbe81-40cd-4a79-b992-9fc71d0f06d4"  # daf804.txt.gz, permit master
NOC_ACTIONS = [("Replacement", {"UST Replacement"}), ("New", {"UST Installation", "AST Installation"}),
               ("Remove", {"UST Removal", "UST Abandonment"}), ("Repair", {"UST Repair", "UST Return to Service"}),
               ("Alteration", {"UST Improvement", "UST Stage I", "AST Stage I"})]

par = {r["prop_id"]: r for r in pq.read_table(PIDX, columns=["prop_id", "property_cid", "jurisdiction"]).to_pylist()}
published = set(pq.read_table(PI, columns=["parcel_identifier"]).column(0).to_pylist())
validator = jsonschema.Draft7Validator(json.load(open(SCHEMA)), format_checker=jsonschema.FormatChecker())


def links(path):
    path = path if os.path.isabs(path) else os.path.join(OUT, path)
    return [json.loads(l) for l in (gzip.open(path, "rt") if path.endswith(".gz") else open(path))]


def pi(request_url, rid, **kw):
    rec = {"source_http_request": {"method": "GET", "url": request_url}, "request_identifier": rid,
           "contractor_type": None, "completion_date": None}
    rec.update(kw)
    return rec


def pst_row(r):
    f = r["fac"]
    if r["kind"] == "NOC":
        work = set(r["work"])
        action = next((a for a, w in NOC_ACTIONS if work & w), "Other")
        rec = pi(PST_URL.format("pst_const_notif.txt"), r["id"], improvement_type="CommercialConstruction",
                 improvement_action=action, improvement_status="Permitted", permit_required=True,
                 permit_number=r["id"].split("-")[-1], application_received_date=r["received"])
        extra = {"work": r["work"], "scheduled_construction_date": r["scheduled"], "description": r["desc"]}
    elif r.get("install"):
        rec = pi(PST_URL.format("pst_ust.txt" if r["kind"] == "UST" else "pst_ast.txt"), r["id"],
                 improvement_type="CommercialConstruction", improvement_action="New", improvement_status="Completed",
                 completion_date=r["install"])
        extra = {"tank_id": r["tank_id"], "tank_status": r["status"], "registered": r["registered"]}
    else:
        return None  # registration without an install date
    return rec, {"date_year_only": r["date"].endswith("-01-01")}, {
        "source": "tceq_pst", "kind": r["kind"], "link": r["how"], "facility_id": f["fac_id"], "facility_name": f["name"],
        "facility_type": f["type"], "site_address": f"{f['addr']}, {f['city']} TX {f['zip']}", **extra}


def rrc_row(r):
    if not r["spud"]:
        return None
    rec = pi(RRC_URL, r["id"], improvement_type="WellPermit", improvement_action="New",
             improvement_status="Cancelled" if r["cancelled"] else "Permitted", permit_required=True,
             permit_number=r["permit_no"], permit_issue_date=r["issued"], application_received_date=r["received"])
    return rec, {"owner_approved_spud_date_only": True}, {
        "source": "rrc_drilling_permits", "link": r["how"], "api": r["api"], "lease": r["lease"], "well_no": r["well_no"],
        "operator_no": r["operator_no"], "spud_date": r["spud"], "surface_location_nad83": r["coords"]}


def fcc_row(r):
    rec = pi(FCC_URL, r["id"], improvement_type="CommercialConstruction", improvement_action="New",
             improvement_status="Completed", completion_date=r["date"], permit_number=r["registration"])
    return rec, {"pending_owner_decision": True, "registration_not_permit": True}, {
        "source": "fcc_asr", "link": r["how"], "registration": r["registration"], "asr_status": r["status"],
        "date_issued": r["issued"], "date_dismantled": r["dismantled"], "structure_type": r["structure_type"],
        "owner": r["owner"], "site_address": f"{r['address']}, {r['city']} TX {r['zip']}", "point_nad83": r["coords"]}


def tgr_row(r):
    if r["in_twdb"]:
        return None  # the same well is already published through TWDB
    drill = r["work"] == "drill"
    rec = pi(TGR_URL, r["id"], improvement_type="WellPermit", improvement_action="New" if drill else "Remove",
             improvement_status="Completed" if r["completed"] else "Permitted", permit_required=True,
             permit_number=r["district_id"], completion_date=r["date"] if r["completed"] else None)
    return rec, {}, {"source": "tgr_gcd", "work": r["work"], "link": r["how"], "well_id": r["well_id"],
                     "application_type": r["app_type"], "well_status": r["well_status"], "well_use": r["well_use"],
                     "owner": r["owner"], "address": r["address"], "district_parcel": r["district_parcel"],
                     "state_well_report": r["state_well_report"], "plugging_report": r["plugging_report"],
                     "work_date": r["date"], "point": r["coords"]}


report = {}
for name, src, fn, out in (("tceq_pst", "tceq_pst-links.jsonl.gz", pst_row, "tceq_pst-staged.jsonl.gz"),
                           ("rrc_wellpermit", "rrc_drilling_permits-links.jsonl.gz", rrc_row,
                            "rrc_wellpermit-staged.jsonl.gz"),
                           ("fcc_asr", FCC, fcc_row, "excluded/fcc_asr-pending-owner-decision.jsonl.gz"),
                           ("tgr_wellpermit", TGR, tgr_row, "tgr_wellpermit-staged.jsonl.gz")):
    rows, errors, not_in_county = [], [], set()
    for r in links(src):
        got = fn(r)
        if not got:
            continue
        rec, flags, prov = got
        rec = {k: v for k, v in rec.items() if v is not None or k in ("contractor_type", "completion_date")}
        errs = [e.message for e in validator.iter_errors(rec)]
        if errs:
            errors.append({"id": r["id"], "errors": errs})
            continue
        p = par.get(r["prop_id"])
        if not p:  # situs parcel with no property in the County group: nothing to attach the record to
            not_in_county.add(r["prop_id"])
            continue
        rows.append({"prop_id": r["prop_id"], "property_cid": p["property_cid"], "jurisdiction": p["jurisdiction"],
                     "first_permit": r["prop_id"] not in published, "counted": p["jurisdiction"] not in NOT_COUNTED,
                     "flags": flags, "provenance": prov, "property_improvement": rec})
    with gzip.open(os.path.join(STAGE, out), "wt") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    props = {r["prop_id"] for r in rows}
    first = {r["prop_id"] for r in rows if r["first_permit"]}
    report[name] = {"file": out, "records": len(rows), "validation_errors": len(errors), "linked_props_not_in_county_group": len(not_in_county), "error_sample": errors[:5],
                    "properties": len(props), "first_permit_properties_all": len(first),
                    "first_permit_properties_counted": len({r["prop_id"] for r in rows if r["first_permit"] and r["counted"]}),
                    "by_action": dict(collections.Counter(r["property_improvement"].get("improvement_action") for r in rows)),
                    "by_status": dict(collections.Counter(r["property_improvement"]["improvement_status"] for r in rows)),
                    "by_kind": dict(collections.Counter(r["provenance"].get("kind", "W-1") for r in rows)),
                    "date_year_only": sum(1 for r in rows if r["flags"].get("date_year_only"))}
json.dump(report, open(os.path.join(STAGE, "staged-report.json"), "w"), indent=1)
print(json.dumps(report, indent=1))
