#!/usr/bin/env python3
"""Parse each state-permits source, decide eligibility, link eligible records to BCAD properties and run
precision checks.

Link rule (session matcher lib/match.py, unchanged): street number + street name key, first within the
record's ZIP ("addr+zip"); only when that misses, the same key county-wide if it names one situs city
("addr-countywide"). A link needs exactly one BCAD parcel; a key on several parcels (units, duplicates) is
"ambiguous" and not linked.

Precision (owner name): a link is name-confirmed when a distinctive token (>= 4 letters, not a generic
business/place word) of a record name (TDLR owner/facility; TCEQ regulated entity and principal) is in a
name BCAD holds for the parcel (2026 owner, UDI owners, DBA, every deed grantor/grantee). Control: the
same record against a random parcel in the same ZIP. Reported over all links and a 300-link random sample.

Usage: link.py <state_permits_dir> <situs.csv.gz> <parcel_index.parquet> <bcad_names_dir> <out_dir>
"""
import collections, csv, glob, gzip, html, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import linkcore as LC  # noqa: E402
from linkcore import toks  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

SP, SITUS, PIDX, NAMES, OUT = sys.argv[1:6]
os.makedirs(OUT, exist_ok=True)
GAP_EXCLUDED = {"San Antonio", "Converse", "Universal City", "Leon Valley", "Balcones Heights"}
FED = {"Fort Sam Houston", "Lackland AFB", "Randolph AFB"}


# ---------------- reference data
SITUS_IX = LC.Situs(SITUS)
link = SITUS_IX.link
byzip_parcels = SITUS_IX.byzip_parcels
pidx = pq.read_table(PIDX, columns=["prop_id", "property_cid", "jurisdiction", "has_published_permit"]).to_pylist()
PAR = {r["prop_id"]: r for r in pidx}
NAME = LC.load_names(NAMES)


# ---------------- sources
def iso(s):
    s = (s or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m and m.group(1) not in ("0001", "1800", "3000"):
        return m.group(0)
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})$", s)
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def receipt(path):
    return json.load(open(path + ".receipt.json"))


def central_registry(fname, source):
    rc = receipt(os.path.join(SP, "countywide/tceq-central-registry", fname))
    by = collections.OrderedDict()
    for r in csv.DictReader(open(os.path.join(SP, "countywide/tceq-central-registry", fname))):
        k = r["additional_id_text"] or r["ref_num_txt"]
        e = by.setdefault(k, {"source": source, "record_id": k, "rows": [], "names": set()})
        e["rows"].append(r)
        e["names"] |= {r["reg_ent_name"], r["princ_name"], r["princ_legal_name"]}
    out = []
    for k, e in by.items():
        r = e["rows"][0]
        a, z = r["re_phys_loc_addr_line_1"], r["re_phys_loc_addr_zip"]
        if not a and r["ai_phys_loc_addr_line_1"]:
            a, z = r["ai_phys_loc_addr_line_1"], (r["ai_phys_loc_addr_zip_full"] or "")[:5]
        out.append({**e, "address": a, "zip": z, "city": r["re_phys_loc_city"] or r["ai_phys_loc_city"],
                    "status": r["additional_id_status"], "regulated_entity": r["ref_num_txt"],
                    "site_name": r["reg_ent_name"], "industry": r["indus_type_cd_name"],
                    "source_http_request": rc["source_http_request"], "receipt_sha256": rc["sha256"],
                    "location_desc": r["re_phys_loc_desc"] or r["ai_phys_loc_desc"]})
    return out


def tdlr():
    D = os.path.join(SP, "countywide/tdlr-tabs")
    listed = {}
    for f in glob.glob(os.path.join(D, "list/*.json")):
        for x in json.load(open(f)).get("data") or []:
            listed[x["ProjectNumber"]] = x
    out = []
    for f in sorted(glob.glob(os.path.join(D, "detail/*.html"))):
        rc = receipt(f)
        s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", open(f, errors="ignore").read())))
        g = lambda lab, nxt: (re.search(re.escape(lab) + r":\s*(.*?)\s*" + nxt, s) or [None, None])[1]
        num = os.path.basename(f)[:-5]
        loc = g("Location Address", "Location County")
        z = re.search(r"(\d{5})(?:-\d{4})?\s*$", loc or "")
        street = re.split(r",?\s+[A-Za-z .]+,\s*TX", loc or "", flags=re.I)[0]
        rec = {"source": "tdlr_tabs", "record_id": num, "address": street, "zip": z.group(1) if z else None,
               "location_address": loc, "registration_date": iso(g("Registration Date", "https")),
               "project_name": g("Project Name", "Project Number"), "facility": g("Facility Name", "Location Address"),
               "start_date": iso(g("Start Date", "Completion Date")), "completion_date_est": iso(g("Completion Date", "Estimated Cost")),
               "estimated_cost": g("Estimated Cost", "Type of Work"), "type_of_work": g("Type of Work", "Type of Funds"),
               "funds": g("Type of Funds", "Scope of Work"), "scope": (g("Scope of Work", "(?:Square Footage|Are the|Current Status)") or "")[:300],
               "status": g("Current Status", "PERSON FILING FORM"), "owner": g("Owner Name", "Owner Address"),
               "source_http_request": rc["source_http_request"], "receipt_sha256": rc["sha256"], "listed": num in listed}
        rec["names"] = {rec["owner"], rec["facility"]}
        out.append(rec)
    return out, len(listed)


def wqgp():
    p = os.path.join(SP, "countywide/tceq-wq-general-permits/bexar.csv")
    return [{"source": "tceq_wqgp", "record_id": r["permit_no"], "program_area": r["program_area"]} for r in csv.DictReader(open(p))]


def agol(sub):
    out = []
    for f in sorted(glob.glob(os.path.join(SP, "unincorporated-bexar/bexar-fm-agol", sub, "page-*.json"))):
        if f.endswith(".receipt.json"):
            continue
        out += [ft["attributes"] for ft in json.load(open(f)).get("features", [])]
    return out


# ---------------- eligibility (see ELIGIBILITY in the report)
TXR15_OK = {"ACTIVE", "EXPIRED", "CANCELLED"}          # coverage was granted (cancelled = terminated by NOT)
EAPP_OK = {"ACTIVE", "EXPIRED", "CANCELLED", "INACTIVE"}
TDLR_BAD = re.compile(r"cancel|withdraw|void|inactive", re.I)
# NAICS 2371xx water/sewer/power/pipeline lines, 237210 land subdivision, 2373xx highways/streets/bridges,
# 2211xx power generation/transmission, 4861/4862 pipelines.
LINEAR = re.compile(r"^(2371\d\d|237210|2373\d\d|2211\d\d|486[12]\d\d)\b")
LINEAR_NAME = re.compile(r"\bTXDOT\b|DEPARTMENT OF TRANSPORTATION|\bCSJ\b|\bPIPELINE\b|TRANSMISSION LINE|\bSUBDIVISION\b|\bUNIT \d|\bPHASE \d", re.I)

recs = {}
recs["tceq_txr15"] = central_registry("bexar_storm_txr15.csv", "tceq_txr15")
recs["tceq_eapp"] = central_registry("bexar_eapp.csv", "tceq_eapp")
recs["tdlr_tabs"], tdlr_listed = tdlr()
inelig = {
    "tceq_ossf": (sum(1 for _ in csv.DictReader(open(os.path.join(SP, "countywide/tceq-central-registry/bexar_ossf.csv")))),
                  "Program OSSFOL: rows are individual OSSF registrants with no site address (10 of 1,213 have one) - a license/registration of a person, not a permit for work on a property"),
    "tceq_wqgp": (len(wqgp()), "Industrial stormwater (TXR05 MSGP, TXRNE no-exposure) and wastewater (TXG1/TXG3) general-permit coverages: authorizations to operate/discharge at a facility, not improvement work"),
    "fm_fireworks": (len(agol("firework-stands")), "Seasonal operational permits to sell fireworks from a temporary stand (vendor, stand count, district): no construction, alteration or installation on the parcel, mostly roadside leased lots; no property_improvement improvement_type fits"),
    "fm_occupancies": (len(agol("fm-occupancies")), "Fire Marshal pre-incident occupancy inventory (occupancy type, alarm/key locations): an inspection/pre-plan record of a business, not a permit; page 00000 says exceededTransferLimit so the capture is also incomplete"),
}

report = {"sources": {}, "ineligible_sources": {k: {"records": n, "reason": why} for k, (n, why) in inelig.items()}}
links_all = []
random.seed(20261127)
for src, rs in recs.items():
    st = collections.Counter()
    for r in rs:
        why = None
        if src == "tceq_txr15" and r["status"] not in TXR15_OK:
            why = f"status {r['status'] or 'blank'} (coverage not granted)"
        elif src in ("tceq_txr15", "tceq_eapp") and LINEAR.search(r.get("industry") or ""):
            why = "linear or area-wide project (roads, utility lines, pipelines, land subdivision): not work on one parcel"
        elif src in ("tceq_txr15", "tceq_eapp") and any(LINEAR_NAME.search(n or "") for n in r["names"]):
            why = "linear or area-wide project (roads, utility lines, pipelines, land subdivision): not work on one parcel"
        if src == "tceq_eapp" and r["status"] not in EAPP_OK:
            why = f"status {r['status'] or 'blank'} (plan not approved)"
        if src == "tdlr_tabs" and r["status"] and TDLR_BAD.search(r["status"]):
            why = f"status {r['status']}"
        r["eligible"] = why is None
        r["ineligible_reason"] = why
        st["records"] += 1
        if why:
            st["ineligible:" + why] += 1
            continue
        st["eligible"] += 1
        res, miss = link(r["address"] or "", r.get("zip"))
        if not res:
            r["unlinked"] = miss
            st["unlinked:" + miss] += 1
            continue
        pid, tier = res
        p = PAR.get(pid)
        r.update(prop_id=pid, tier=tier, jurisdiction=p["jurisdiction"] if p else "not-in-county-group",
                 property_cid=p["property_cid"] if p else None, has_published_permit=bool(p and p["has_published_permit"]))
        st["linked"] += 1
        st["linked_" + tier] += 1
        rt = set().union(*[toks(n) for n in r["names"] if n])
        r["name_confirmed"] = bool(rt & NAME.get(pid, set()))
        ctl = random.choice(byzip_parcels.get((r.get("zip") or "")[:5]) or [pid])
        r["control_confirmed"] = bool(rt & NAME.get(ctl, set()))
        links_all.append(r)
    report["sources"][src] = dict(st)

# precision per source and tier
for src in recs:
    L = [r for r in links_all if r["source"] == src]
    samp = random.sample(L, min(300, len(L)))
    def rate(xs, k):
        return round(sum(x[k] for x in xs) / len(xs), 4) if xs else None
    report["sources"][src]["precision"] = {
        "all_links": {"n": len(L), "name_confirmed": rate(L, "name_confirmed"), "control_random_parcel_same_zip": rate(L, "control_confirmed")},
        "sample_300": {"n": len(samp), "name_confirmed": rate(samp, "name_confirmed"), "control": rate(samp, "control_confirmed")},
        "by_tier": {t: {"n": len(x), "name_confirmed": rate(x, "name_confirmed"), "control": rate(x, "control_confirmed")}
                    for t in ("addr+zip", "addr-countywide") for x in [[r for r in L if r["tier"] == t]]},
    }
    with open(os.path.join(OUT, f"sample300-{src}.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["record_id", "address", "zip", "prop_id", "tier", "jurisdiction", "record_names", "name_confirmed", "control_confirmed"])
        for r in samp:
            w.writerow([r["record_id"], r["address"], r.get("zip"), r["prop_id"], r["tier"], r["jurisdiction"],
                        " | ".join(sorted(n for n in r["names"] if n)), r["name_confirmed"], r["control_confirmed"]])
report["tdlr_listed_projects"] = tdlr_listed

# ---------------- staging decision and first permits
# Secondary records are staged only for jurisdictions whose issuer portal is not minable (unincorporated Bexar and
# the 23 gap cities); San Antonio, Converse, Universal City, Leon Valley and Balcones Heights have their own
# permits in hand. Federal bases, parcels outside the city layer or without published geometry, and parcels not in
# the published County group are not staged.
def unstaged(r):
    j = r["jurisdiction"]
    if j in GAP_EXCLUDED:
        return "jurisdiction-has-issuer-permits"
    if j in FED:
        return "federal"
    if j in ("no-geometry", "Outside city layer"):
        return "jurisdiction-unknown"
    if j == "not-in-county-group":
        return "not-in-published-county-group"
    return None


union_first = set()
union_by_j = collections.Counter()
for src in recs:
    L = [r for r in links_all if r["source"] == src]
    why = collections.Counter()
    staged = []
    for r in L:
        u = unstaged(r)
        r["staged"] = u is None
        r["not_staged_reason"] = u
        if u:
            why[u] += 1
        else:
            staged.append(r)
    props = {r["prop_id"] for r in staged}
    first = {r["prop_id"] for r in staged if not r["has_published_permit"]}
    union_first |= first
    report["sources"][src]["staging"] = {
        "links_staged": len(staged), "links_not_staged": dict(why), "properties_staged": len(props),
        "properties_already_with_published_permit": len(props - first),
        "first_permit_properties": len(first),
        "first_permit_by_jurisdiction": dict(collections.Counter(PAR[p]["jurisdiction"] for p in first).most_common()),
        "precision_staged": {"n": len(staged),
                             "name_confirmed": round(sum(r["name_confirmed"] for r in staged) / len(staged), 4) if staged else None,
                             "control": round(sum(r["control_confirmed"] for r in staged) / len(staged), 4) if staged else None},
    }
report["first_permit_properties_union"] = len(union_first)
report["first_permit_union_by_jurisdiction"] = dict(collections.Counter(PAR[p]["jurisdiction"] for p in union_first).most_common())
with gzip.open(os.path.join(OUT, "records.jsonl.gz"), "wt") as fh:
    for src, rs in recs.items():
        for r in rs:
            fh.write(json.dumps({k: (sorted(x for x in v if x) if isinstance(v, set) else v) for k, v in r.items() if k != "rows"}) + "\n")
json.dump(report, open(os.path.join(OUT, "link-report.json"), "w"), indent=1)
print(json.dumps(report, indent=1))
