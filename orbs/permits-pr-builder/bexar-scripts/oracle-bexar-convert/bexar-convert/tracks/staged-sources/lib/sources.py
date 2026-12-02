"""Loaders for the staged first-permit sources (one function per source).

Each loader returns (records, report). A record is
  {source, jurisdiction, source_record_id, permit_number, pid, rule, fields, source_http_request}
where pid is the BCAD property the record links to (or None, with rule = the unlinked reason),
permit_number is the jurisdiction's own number or None (never made up), and fields holds only
the non-personal values transform/handler.js maps. Names, phones, e-mail addresses and
driller/installer/contractor text are not copied.
"""
import collections
import csv
import datetime
import glob
import gzip
import hashlib
import io
import json
import os
import re
import urllib.parse
import zipfile


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def request(url):
    """GET source_http_request in the lexicon form: query string in multiValueQueryString, and path
    characters outside [#a-zA-Z0-9._%-] percent-encoded (the class's url pattern)."""
    import urllib.parse
    u = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(urllib.parse.unquote(u.path), safe="/#-._")
    out = {"method": "GET", "url": f"{u.scheme}://{u.netloc}{path}"}
    q = urllib.parse.parse_qs(u.query, keep_blank_values=True)
    if q:
        out["multiValueQueryString"] = q
    return out


def mdy(s):
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", str(s or "").strip())
    return f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}" if m else None


# ------------------------------------------------------------------ TDHCA --

TDHCA_KEEP = ("HOME_LABEL_NBR", "INSTALL_DATE", "INSTALL_FORM_T_RECVD_DATE", "INSTALL_INSPECTION_DATE",
              "INSTALL_HOME_NEW_FLAG", "INSTALL_COUNTY_NAME")


def tdhca(cfg, linker):
    """TDHCA Manufactured Housing installation reports (secondary state source), one ZIP per year."""
    rep, recs, seen = collections.Counter(), [], set()
    for zp in sorted(glob.glob(os.path.join(cfg["dir"], "mh-install-bexar-*.zip"))):
        rc = json.load(open(zp + ".receipt.json"))
        if rc.get("sha256") != sha256(zp):
            rep["zip_receipt_mismatch"] += 1
            continue
        z = zipfile.ZipFile(zp)
        (name,) = z.namelist()
        rows = list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="latin-1", newline="")))
        if rc.get("reported_count") is not None and rc["reported_count"] != len(rows):
            rep["zip_row_count_mismatch"] += 1
        req = request(rc["session_steps"][0]["url"])
        for r in rows:
            rep["rows"] += 1
            if r["INSTALL_COUNTY_NAME"].strip().upper() != "BEXAR":
                rep["not_bexar"] += 1
                continue
            d = mdy(r["INSTALL_DATE"])
            rid = f"TDHCA-{r['HOME_LABEL_NBR'].strip()}-{d or 'nodate'}"
            if rid in seen:
                rep["duplicate_report"] += 1
                continue
            seen.add(rid)
            m = re.search(r"\b(\d{5})(-\d{4})?\s*$", r["SITE_ADDR_LINE3"].strip())
            pid, basis = linker.link(r["SITE_ADDR_LINE1"], [m[1]] if m else [])
            rep[f"link:{basis}"] += 1
            recs.append({"source": "tdhca-mh-installation", "jurisdiction": "TX-TDHCA", "source_record_id": rid,
                         "permit_number": None, "pid": pid, "rule": basis,
                         "fields": {k: r[k].strip() for k in TDHCA_KEEP}, "source_http_request": req})
    return recs, rep


# ------------------------------------------------------------------- TWDB --

TWDB_DROP_USES = {"Injection", "Test Well"}  # remediation / exploratory, not a site improvement (operator)


def twdb(cfg, linker=None):
    """TWDB submitted driller reports, water wells (secondary state source), linked by the sender
    (lat/long inside exactly one BCAD parcel, >= 5 m from its edge)."""
    rep, recs = collections.Counter(), []
    req = request(cfg["url"])
    for line in open(cfg["links"]):
        r = json.loads(line)
        rep["rows"] += 1
        if r["proposed_use"] in TWDB_DROP_USES:
            rep[f"dropped_use:{r['proposed_use']}"] += 1
            continue
        x = r["record"]
        recs.append({"source": "twdb-well-report", "jurisdiction": "TX-TWDB",
                     "source_record_id": f"TWDB-{r['well_report_tracking_number']}", "permit_number": None,
                     "pid": str(r["parcel_identifier"]), "rule": "point-in-one-parcel-5m",
                     "fields": {"WellReportTrackingNumber": x["WellReportTrackingNumber"], "ProposedUse": x["ProposedUse"],
                                "TypeOfWork": x["TypeOfWork"], "DrillingStartDate": x["DrillingStartDate"],
                                "DrillingEndDate": x["DrillingEndDate"], "DateSubmitted": x["DateSubmitted"]},
                     "source_http_request": req})
    return recs, rep


# ----------------------------------------------------------------- SA ROW --

def sa_row(cfg, linker=None):
    """City of San Antonio ROW Permitting layer, primary rule set (non-utility driveway, sidewalk and
    service-connection work), linked by the sender (address situs and/or point in parcel)."""
    rep, recs = collections.Counter(), []
    body = {}
    for p in sorted(glob.glob(os.path.join(cfg["pages"], "row_permitting_*.json"))):
        if p.endswith(".receipt.json"):
            continue
        rc = json.load(open(p + ".receipt.json"))
        if rc.get("sha256") != sha256(p):
            rep["page_receipt_mismatch"] += 1
            continue
        for f in json.load(open(p))["features"]:
            a = f["attributes"]
            body[a["RECORD_ID"]] = (a, request(rc["source_http_request"]["url"]))
    work = {r["ap_number"]: r["work"] for r in csv.DictReader(open(cfg["links_all"]))}
    for r in csv.DictReader(open(cfg["links"])):
        rep["rows"] += 1
        n = r["ap_number"].strip()
        if n not in body:
            rep["not_in_pages"] += 1
            continue
        a, req = body[n]
        recs.append({"source": "cosa-row", "jurisdiction": "San Antonio", "source_record_id": n, "permit_number": n,
                     "pid": r["bcad_prop_id"], "rule": r["rule"],
                     "fields": {"RECORD_ID": n, "STATUS": a["STATUS"], "CREATE_DATE": a["CREATE_DATE"], "work": work.get(n)},
                     "source_http_request": req})
    return recs, rep


# ---------------------------------------------------------- SA demolition --

def mdy_time(s):  # "1/31/2020 15:24" -> "2020-01-31"
    return mdy(str(s or "").strip().split(" ")[0])


def sa_demolition(cfg, linker=None):
    """City of San Antonio Demo_Permits layer (DSD demolition permits), linked by the sender (current
    situs, address point or situs address agree). Comments are not copied (they carry staff names)."""
    rep, recs = collections.Counter(), []
    body = {}
    for p in sorted(glob.glob(os.path.join(cfg["pages"], "demo-permits-p*.json"))):
        if p.endswith(".receipt.json"):
            continue
        rc = json.load(open(p + ".receipt.json"))
        if rc.get("http_status") != 200 or rc.get("sha256") != sha256(p):
            rep["page_receipt_mismatch"] += 1
            continue
        for f in json.load(open(p))["features"]:
            a = f["attributes"]
            body[str(a["APNO"]).strip()] = (a, request(rc["source_http_request"]["url"]))
    import gzip
    for line in gzip.open(cfg["links"], "rt"):
        r = json.loads(line)
        rep["rows"] += 1
        n = str(r["ap_number"]).strip()
        if n not in body:
            rep["not_in_pages"] += 1
            continue
        a, req = body[n]
        recs.append({"source": "cosa-demolition", "jurisdiction": "San Antonio", "source_record_id": n, "permit_number": n,
                     "pid": str(r["bcad_prop_id"]), "rule": r["rule"],
                     "fields": {"APNO": n, "APTYPE": a.get("APTYPE"), "applied": mdy_time(a.get("APDTTM")),
                                "issued": mdy_time(a.get("ISSDTTM"))},
                     "source_http_request": req})
    return recs, rep


# ------------------------------------------------------------- Olmos Park --

OP_HDR = re.compile(r"From:\s*(\d+/\d+/\d{4})\s+To:\s*(\d+/\d+/\d{4})")
OP_ROW = re.compile(r"^(?P<type>.*?)\s*(?P<num>\b20\d\d-\d{4,5}\b)\s+(?P<addr>\d+[A-Za-z]?\s.*?)(?=\s{2,}|$)")
OP_DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")


def olmos_park(cfg, linker):
    """Olmos Park MGO 'Fees Collected By Permit Type' reports in City Council packets (CivicClerk).
    One record per permit number; a fee name is kept only from the permit's own line."""
    rep = collections.Counter()
    receipts = {}
    for line in open(os.path.join(cfg["dir"], "raw", "receipts.tsv")):
        at, url, code, size, sha, path = line.rstrip("\n").split("\t")
        receipts[os.path.basename(path)[:-4]] = {"url": url, "code": code, "sha256": sha,
                                                  "path": os.path.join(cfg["dir"], path)}
    per = collections.OrderedDict()
    for name in sorted(receipts):
        rc = receipts[name]
        if rc["code"] != "200" or sha256(rc["path"]) != rc["sha256"]:
            rep["packet_receipt_mismatch"] += 1
            continue
        lines = open(rc["path"][:-4] + ".txt").read().splitlines()
        # every report page repeats the title; a page's rows follow within 400 lines of it
        issued_col, until = None, -1
        for i, l in enumerate(lines):
            if "Fees Collected By Permit Type" in l:
                until, issued_col = i + 400, None
                continue
            if i > until:
                continue
            if l.lstrip().startswith("Permit Type") and "Permit Number" in l:
                issued_col = l.find("Issued Date") if "Issued Date" in l else None
                continue
            m = OP_ROW.match(l)
            if not m:
                continue
            rep["fee_lines"] += 1
            issued = None
            if issued_col is not None:
                for d in OP_DATE.finditer(l):
                    if abs(d.start() - issued_col) <= 4:
                        issued = mdy(d.group())
            e = per.setdefault(m["num"], {"address": " ".join(m["addr"].split()), "fee_names": [], "issued": set(),
                                         "packet": name, "url": rc["url"]})
            if m["type"].strip() and not OP_DATE.fullmatch(m["type"].strip()):
                e["fee_names"].append(" ".join(m["type"].split()))
            if issued:
                e["issued"].add(issued)
    recs = []
    for n, e in per.items():
        pid, basis = linker.link(e["address"], ["78212", "78209"])
        rep[f"link:{basis}"] += 1
        recs.append({"source": "olmos-park-mgo-fees", "jurisdiction": "Olmos Park", "source_record_id": n,
                     "permit_number": n, "pid": pid, "rule": basis,
                     "fields": {"fee_names": sorted(set(e["fee_names"])),
                                "issued": sorted(e["issued"])[0] if len(e["issued"]) == 1 else None,
                                "packet": e["packet"]},
                     "source_http_request": request(e["url"])})
    rep["permits"] = len(recs)
    return recs, rep


# ------------------------------------------------- packet sources (BH, CG) --

def provenance(path):
    return {r["source_file"]: r for r in csv.DictReader(open(path))
            if r["http_status"] == "200" and r["sha256_matches_receipt"] == "True"}


def balcones_heights(cfg, linker=None):
    """Balcones Heights permit tables (iWorQ / Cloudpermit) in City Council packets, linked by the
    sender (house number + street to County situs within the city's zips, unique only)."""
    rep, recs = collections.Counter(), []
    prov = provenance(cfg["provenance"])
    for r in csv.DictReader(open(cfg["links"])):
        rep["rows"] += 1
        if r["non_construction_hint"] == "True":
            rep["dropped:non_construction"] += 1
            continue
        if r["category"].strip().upper().startswith("RPRIP"):  # rental property registration/inspection
            rep["dropped:rental_registration"] += 1
            continue
        if not r["category"].strip() or r["category_source"] == "unknown":
            rep["dropped:no_category"] += 1
            continue
        p = prov.get(r["source_file"])
        if p is None:
            rep["dropped:no_provenance"] += 1
            continue
        recs.append({"source": "balcones-heights-packet", "jurisdiction": "Balcones Heights",
                     "source_record_id": r["ap_number"], "permit_number": r["ap_number"], "pid": r["bcad_prop_id"],
                     "rule": r["rule"],
                     "fields": {"category": r["category"], "work_type": r["work_type"], "submitted": r["submitted"],
                                "issued": r["issued"], "vendor": r["vendor"], "source_file": r["source_file"], "page": r["page"]},
                     "source_http_request": request(p["url"])})
    return recs, rep


CG_DROP = {"FOOD LICENSE", "NEW BUSINESS REGISTRATION", "TEMPORARY SIGN", "GCC-PLAT RECORDED"}


def china_grove(cfg, linker=None):
    """China Grove permit lists in staff/mayor reports (image tables transcribed by the sender).
    The lists print no permit number: permit_number is None, the record key is the sender's
    CG-<month>-<address> key plus the printed description."""
    rep, recs, seen = collections.Counter(), [], set()
    prov = provenance(cfg["provenance"])
    for r in csv.DictReader(open(cfg["links"])):
        rep["rows"] += 1
        desc = " ".join(r["description"].upper().split())
        if desc in CG_DROP:
            rep["dropped:not_an_improvement"] += 1
            continue
        p = prov.get(r["source_file"])
        if p is None:
            rep["dropped:no_provenance"] += 1
            continue
        rid = f"{r['ap_number']}-{re.sub(r'[^A-Z0-9]+', '-', desc).strip('-')}"
        if rid in seen:
            rep["duplicate_row"] += 1
            continue
        seen.add(rid)
        recs.append({"source": "china-grove-report", "jurisdiction": "China Grove", "source_record_id": rid,
                     "permit_number": None, "pid": r["bcad_prop_id"], "rule": "address_situs:china-grove",
                     "fields": {"description": desc, "month": r["month"], "source_file": r["source_file"], "page": r["page"]},
                     "source_http_request": request(p["url"])})
    return recs, rep


# --------------------------------------------------------- Universal City --

def universal_city(cfg, linker=None):
    """Universal City SmartGov parcel pages: issued permits listed on a parcel page whose situs
    belongs to exactly one BCAD property (the sender's multi-BCAD rule is not used)."""
    rep, recs = collections.Counter(), []
    pages = {}
    for rp in glob.glob(os.path.join(cfg["receipts"], "*.detail.receipt.json")):
        rc = json.load(open(rp))
        html = rp[:-len(".receipt.json")] + ".html"
        if rc.get("http_status") != 200 or rc.get("sha256") != sha256(html):
            rep["page_receipt_mismatch"] += 1
            continue
        pages[" ".join(rc["query"].upper().split())] = rc["url"]
    for r in csv.DictReader(open(cfg["links"])):
        rep["rows"] += 1
        if r["rule"] != "smartgov-parcel-page-situs-single-bcad":
            rep[f"dropped_rule:{r['rule']}"] += 1
            continue
        if r["app_type"].strip().lower().startswith("temporary use"):
            rep["dropped:temporary_use"] += 1
            continue
        url = pages.get(" ".join(r["situs"].upper().split()))
        if url is None:
            rep["dropped:no_page_receipt"] += 1
            continue
        recs.append({"source": "universal-city-smartgov", "jurisdiction": "Universal City",
                     "source_record_id": r["ap_number"], "permit_number": r["ap_number"], "pid": r["bcad_prop_id"],
                     "rule": r["rule"], "fields": {"app_type": r["app_type"], "status": r["status"], "issued": r["issued"]},
                     "source_http_request": request(url)})
    return recs, rep


# ------------------------------------------------------------ part 5 sets --

LV_ISSUED = re.compile(r"ISSUED|CLOSED|COMPLETE")
# not building permits, or no single trade printed (the handler maps the rest with LV_RULES)
LV_OUT_OF_SCOPE = re.compile(r"SIGN|LIQUOR|PEDDLER|BULK WATER|CERTIFICATE|MAKE READY|PLATTING|IMPERVIOUS|^\s*$|^CONSTRUCTION \(")


def leon_valley(cfg, linker=None):
    """Leon Valley monthly permit reports (city PDFs, live, older and Wayback copies), linked by the sender
    (house number + street to County situs, one BCAD account). Every PDF must match its receipt (HTTP 200);
    the request is the GET of that PDF. Only issued or closed permits; the handler keeps only building trades."""
    rep, recs, pdf = collections.Counter(), [], {}
    for p in glob.glob(os.path.join(cfg["receipts"], "*.receipt.json")):
        rc = json.load(open(p))
        f = p[: -len(".receipt.json")]
        if rc.get("http_status") == 200 and os.path.exists(f) and sha256(f) == rc["sha256"]:
            m = re.match(r"^(https://web\.archive\.org/web/\w+/)(.+)$", rc["url"])
            if m:  # Wayback copy: the archived URL is one path segment (the class url pattern has no empty segments)
                import urllib.parse
                pdf[os.path.basename(f)] = {"method": "GET", "url": m[1] + urllib.parse.quote(urllib.parse.unquote(m[2]), safe="")}
            else:
                pdf[os.path.basename(f)] = request(rc["url"])
        else:
            rep["pdf_receipt_mismatch"] += 1
    for r in csv.DictReader(open(cfg["links"], encoding="utf-8-sig")):
        rep["rows"] += 1
        url = pdf.get(os.path.basename(r["source_pdf"]))
        if url is None:
            rep["dropped:no_verified_pdf"] += 1
            continue
        if not LV_ISSUED.search(r["status"].upper()):
            rep["dropped:not_issued"] += 1
            continue
        if LV_OUT_OF_SCOPE.search(" ".join(r["app_type"].upper().split())):
            rep["dropped:out_of_scope_type"] += 1
            continue
        recs.append({"source": "leon-valley-report", "jurisdiction": "Leon Valley",
                     "source_record_id": r["ap_number"], "permit_number": r["ap_number"], "pid": r["bcad_prop_id"],
                     "rule": r["rule"], "fields": {"app_type": r["app_type"], "status": r["status"], "created": r["created"],
                                "issued": r.get("issued") or None},
                     "source_http_request": url})
    return recs, rep


SWQ_LAYER = "https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query"
SWQ_ISSUED = {"Permit Issued", "Completed"}


def swq(cfg, linker=None):
    """Bexar County Public Works storm water quality permits (open layer), lot or single-home records only,
    linked by the sender (point in one current BCAD parcel, confirmed by situs address or lot/block). The
    request is the layer query for that permit number. Only issued or completed permits."""
    rep, recs = collections.Counter(), []
    for r in csv.DictReader(open(cfg["links"], encoding="utf-8-sig")):
        rep["rows"] += 1
        if r["status"] not in SWQ_ISSUED:
            rep[f"dropped:status:{r['status']}"] += 1
            continue
        n = r["permit_number"].strip()
        recs.append({"source": "bexar-swq-permit", "jurisdiction": "Bexar County",
                     "source_record_id": n, "permit_number": n, "pid": r["bcad_prop_id"], "rule": f"swq-point-{r['check']}",
                     "fields": {"status": r["status"], "issued": r["issued_date"] or None},
                     "source_http_request": {"method": "GET", "url": SWQ_LAYER, "multiValueQueryString": {
                         "where": [f"PERMIT_NUMBER='{n}'"], "outFields": ["*"], "f": ["json"]}}})
    return recs, rep


def mgo(cfg, linker=None):
    """MGO Connect search results of the cities on that portal (Live Oak, Alamo Heights, Terrell Hills, Windcrest,
    Shavano Park, Olmos Park, Hill Country Village), linked by the sender (mgo_city_link.py: parcel id + address, or a unique exact address in the
    city's zips). Each raw window file must match its city's receipt (HTTP 200); the request is that search POST.
    Only rows the sender classed as issued (Permit Issued, Project Closed/Complete); statuses that do not show
    issuance (Expired, Closed, Open) are left out. projectName and description (owner names) are not copied; a row the
    sender marks scope "demolition" (hand-read structure demolition, description kept in the sender's links) is mapped as one.
    The record key is MGO-<city prefix>-<number>: bare MGO numbers repeat across cities."""
    rep, recs = collections.Counter(), []
    for c in cfg["cities"]:
        req = {}
        for line in open(c["receipts"]):
            rc = json.loads(line)
            f = os.path.join(c["raw"], os.path.basename(rc["file"]))
            if rc.get("city") != c["name"] or rc.get("status") != 200 or not os.path.exists(f) or sha256(f) != rc["sha256"]:
                continue
            req[os.path.basename(f)] = {"method": "POST", "url": rc["request"]["url"],
                                        "headers": {"content-type": "application/json"}, "json": json.loads(rc["request"]["body"])}
        for line in open(c["links"]):
            r = json.loads(line)
            rep[f"{c['prefix']}:rows"] += 1
            if r["status_class"] != "issued":
                rep[f"{c['prefix']}:dropped:status:{r['status']}"] += 1
                continue
            if r["raw_file"] not in req:
                rep[f"{c['prefix']}:dropped:no_verified_window"] += 1
                continue
            n = r["permit_number"].strip()
            recs.append({"source": "mgo-connect", "jurisdiction": c["name"], "source_record_id": f"MGO-{c['prefix']}-{n}",
                         "permit_number": n, "pid": str(r["bcad_prop_id"]), "rule": r["rule"],
                         "fields": {"work_type": r["work_type"], "status": r["status"], "created": r["date_created"],
                                    **({"scope": r["scope"]} if r.get("scope") else {})},
                         "source_http_request": req[r["raw_file"]]})
    return recs, rep


def fetched(path):
    """URLs of a receipts JSONL ({url, status, sha256, ...}) fetched with HTTP 200."""
    return {r["url"] for r in map(json.loads, open(path)) if r.get("status") == 200}


# printed type words of the Balcones Heights permit lists; the first other word starts a name
BH_TYPE_WORD = re.compile(r"^(PLUMBING|CONSTRUCTION|HVAC|CERTIFICATE|OF|OCCUPANCY|ELECTRICAL|ROOF|FLATWORK|FENCE|MECHANICAL|"
                          r"FOUNDATION|W/|ACCESSORY|BUILDING|W/ELECTRICAL|WORK|PERMIT|REMODEL|-|COMMERCIAL|RESIDENTIAL|"
                          r"DUMPSTER|SOLAR|SIGN|SIGN\(S\)|SIGN-|MONUMENT|POLE|&|WALL|GENERAL|ABATEMENT-|INVOICE|DEMOLITION|FIRE|"
                          r"ALARM|IRRIGATION|/|LANDSCAPE|TREE|PLANTING|REMOVAL|DRIVEWAY|WINDOW)$")
BH_OUT = re.compile(r"CERTIFICATE|C OF O|PLAN REVIEW|SIGN|DUMPSTER|ABATEMENT")


def bh_type_words(s):
    out = []
    for w in str(s or "").upper().split():
        if not BH_TYPE_WORD.match(w):
            break
        out.append(w)
    return " ".join(out).strip(" -/&")


def balcones_heights_packets(cfg, linker=None):
    """Balcones Heights council packets 2017-2025 (Monthly Permit Report rows and inspection logs), linked by the
    sender (unique exact address within the city's zips). A permit is kept when its packet was fetched (HTTP 200
    receipt; the PDFs stay with the sender) and some printed type or inspection is in scope: permits whose only
    entries are certificates of occupancy, plan review, signs, dumpsters or abatement invoices are dropped.
    permit_type is cut to its type words (names follow them); applicant/project names are not copied."""
    rep, recs = collections.Counter(), []
    ok = fetched(cfg["receipts"])
    for r in map(json.loads, open(cfg["permits"])):
        rep["rows"] += 1
        if r["source_http_request"]["url"] not in ok:
            rep["dropped:no_receipt"] += 1
            continue
        category = bh_type_words(r["permit_type"])
        inspections = sorted({" ".join(e["inspection_type"].upper().split()) for e in r.get("evidence") or [] if e.get("inspection_type")})
        texts = [t for t in [category] + inspections if t]
        if not texts or all(BH_OUT.search(t) for t in texts):
            rep["dropped:out_of_scope_only"] += 1
            continue
        recs.append({"source": "balcones-heights-packet", "jurisdiction": "Balcones Heights",
                     "source_record_id": r["permit_number"], "permit_number": r["permit_number"],
                     "pid": str(r["bcad_property_id"]), "rule": r["link_method"],
                     "fields": {"category": category, "work_type": "", "submitted": None, "issued": r["permit_issue_date"],
                                "inspections": [t for t in inspections if not BH_OUT.search(t)],
                                "source_file": r["source_document"]["raw_file"], "page": r["source_document"]["page"]},
                     "source_http_request": r["source_http_request"]})
    return recs, rep


def china_grove_reports(cfg, linker=None):
    """China Grove monthly permit lists (image tables transcribed by the sender) in the newer staged format, mapped
    like china_grove(): no permit number, the sender's list key, the printed type as the description. Applicant
    names are not copied."""
    rep, recs = collections.Counter(), []
    ok = fetched(cfg["receipts"])
    for r in map(json.loads, open(cfg["permits"])):
        rep["rows"] += 1
        desc = " ".join(str(r["permit_type"] or "").upper().split())
        if desc in CG_DROP:
            rep["dropped:not_an_improvement"] += 1
            continue
        if r["source_http_request"]["url"] not in ok:
            rep["dropped:no_receipt"] += 1
            continue
        recs.append({"source": "china-grove-report", "jurisdiction": "China Grove", "source_record_id": r["request_identifier"],
                     "permit_number": None, "pid": str(r["bcad_property_id"]), "rule": r["link_method"],
                     "fields": {"description": desc, "month": r["permit_month"], "source_file": r["source_document"]["raw_file"],
                                "page": r["source_document"]["page"]},
                     "source_http_request": r["source_http_request"]})
    return recs, rep


def fire_marshal(cfg, linker=None):
    """Bexar County Fire Marshal occupancy records (FM_Occupancies_UBC) whose notes show a building permit, for the
    accepted properties only (cfg prop_ids). Every raw page must match its receipt (HTTP 200). Only the event kind
    and a number the notes print are carried: the notes name inspectors, staff and owners, and their dates are
    note dates, not permit dates."""
    rep, recs = collections.Counter(), []
    base = os.path.dirname(cfg["receipts"])
    bad = [r["file"] for r in map(json.loads, open(cfg["receipts"]))
           if r.get("status") != 200 or sha256(os.path.join(base, r["file"])) != r["sha256"]]
    if bad:
        rep["dropped_all:raw_receipt_mismatch"] = len(bad)
        return recs, rep
    keep = {l.strip() for l in open(cfg["prop_ids"]) if l.strip()}
    for r in map(json.loads, open(cfg["links"])):
        rep["rows"] += 1
        pid = r["link"]["prop_id"]
        if pid not in keep:
            rep["dropped:not_accepted"] += 1
            continue
        n = r["permit_numbers"][0] if len(r["permit_numbers"]) == 1 else None
        recs.append({"source": "bexar-fire-marshal", "jurisdiction": "Bexar County", "source_record_id": r["request_identifier"],
                     "permit_number": n, "pid": pid, "rule": "fm-" + r["link"]["method"],
                     "fields": {"kinds": sorted(r["event_kinds"])}, "source_http_request": json.loads(r["source_http_request"])})
    return recs, rep


CONVERSE_ZIPS = ["78109", "78148", "78239", "78244"]


def converse_smartgov(cfg, linker):
    """City of Converse SmartGov permit search results (anonymous Advanced Search, Module=Permitting, one IssuedOn
    day per query), parsed by the sender (keep = construction, trade and fire types). Each result page must match
    its receipt (HTTP 200); the request is that search POST without the client-generated form validator. Linked here
    by address within Converse's zips (lib/linker.py). Numbers #214 already publishes from Converse SmartGov are
    dropped and used as a holdout: the link this loader makes must equal #214's property (report holdout:*).
    cfg links (optional): a sender links file (permit_number, bcad_prop_id, rule); then only those permits are kept,
    linked as the file says (e.g. part 7 situs_bxcomat_unique for rows the address linker left unmatched)."""
    import pyarrow.parquet as pq
    import urllib.parse
    rep, recs = collections.Counter(), []
    rc = {}
    for r in map(json.loads, open(cfg["receipts"])):
        f = os.path.join(cfg["raw"], os.path.basename(r["file"]))
        if r.get("http_status") == 200 and os.path.exists(f) and sha256(f) == r["sha256"]:
            rc[os.path.basename(f)] = r
    t = pq.read_table(os.path.join(cfg["published_pi"], "property_improvement.parquet"),
                      columns=["permit_number", "property_cid", "source_http_request"]).to_pydict()
    par = pq.read_table(os.path.join(cfg["published_pi"], "parcel.parquet"), columns=["property_cid", "parcel_identifier"]).to_pydict()
    c2p = dict(zip(par["property_cid"], map(str, par["parcel_identifier"])))
    pub = collections.defaultdict(set)
    for n, pc, s in zip(t["permit_number"], t["property_cid"], t["source_http_request"]):
        if n and s and "ci-converse-tx.smartgov" in s:
            pub[str(n)].add(c2p.get(pc))
    given = {x["permit_number"]: (str(x["bcad_prop_id"]), x["rule"]) for x in map(json.loads, open(cfg["links"]))} \
        if cfg.get("links") else None
    seen = set()
    for r in csv.DictReader(open(cfg["permits"], encoding="utf-8-sig")):
        rep["rows"] += 1
        if str(r.get("keep", "")).lower() not in ("1", "true", "yes"):
            rep["dropped:type_out_of_scope"] += 1
            continue
        n = r["permit_number"].strip()
        if not n or n in seen:
            rep["dropped:no_number_or_duplicate"] += 1
            continue
        seen.add(n)
        page = rc.get(os.path.basename(r["source_file"]))
        if page is None or page["sha256"] != r["source_sha256"]:
            rep["dropped:no_verified_page"] += 1
            continue
        if given is not None:
            if n not in given:
                rep["dropped:not_in_links_file"] += 1
                continue
            pid, basis = given[n]
        else:
            zips = re.findall(r"\b(\d{5})\b", r.get("city_line") or "")[:1] or CONVERSE_ZIPS
            pid, basis = linker.link(r["site_address"], zips, suffix_rule=cfg.get("suffix_rule", False))
        if n in pub:
            rep["holdout:" + ("unlinked" if pid is None else "same" if pid in pub[n] else "different")] += 1
            rep["dropped:published_in_214"] += 1
            continue
        params = {k: v for k, v in json.loads(r["source_params"]).items() if k != "__submitFormValidator__"} \
            if r.get("source_params") else page.get("params") or {}
        recs.append({"source": "converse-smartgov", "jurisdiction": "Converse", "source_record_id": f"CONVERSE-SG-{n}",
                     "permit_number": n, "pid": pid, "rule": basis if pid else basis,
                     "fields": {"app_type": r["app_type"], "status": r["status"], "issued": r["issued"]},
                     "source_http_request": {"method": page.get("method", "POST"), "url": page["url"],
                                             "headers": {"content-type": "application/x-www-form-urlencoded"},
                                             "body": urllib.parse.urlencode(params, doseq=True)}})
    return recs, rep


def hollywood_park(cfg, linker):
    """Hollywood Park 'Project Master Report' (the city's permit-software export, May 2017), rows transcribed by the
    sender with names stripped; the PDF must match its receipt (HTTP 200). Linked here by address in 78232. Plan-review-
    only entries are dropped; a record is also dropped when its property already has a published permit issued the
    same day (cfg published_pi), the sender's address+date dedupe. permit_number is the city's project number."""
    import pyarrow.parquet as pq
    rep, recs = collections.Counter(), []
    ok = {r["url"]: r for r in csv.DictReader(open(cfg["receipts"])) if r["http_status"] == "200"}
    good = {u for u, r in ok.items() if os.path.exists(cfg["pdf"]) and sha256(cfg["pdf"]) == r["sha256"]}
    t = pq.read_table(os.path.join(cfg["published_pi"], "property_improvement.parquet"), columns=["property_cid", "permit_issue_date"]).to_pydict()
    par = pq.read_table(os.path.join(cfg["published_pi"], "parcel.parquet"), columns=["property_cid", "parcel_identifier"]).to_pydict()
    c2p = dict(zip(par["property_cid"], map(str, par["parcel_identifier"])))
    dates = collections.defaultdict(set)
    for pc, d in zip(*t.values()):
        if d: dates[c2p.get(pc)].add(d)
    for r in csv.DictReader(open(cfg["permits"])):
        rep["rows"] += 1
        if r["source_url"] not in good:
            rep["dropped:no_verified_pdf"] += 1
            continue
        if all("REVIEW PLAN" in s.upper() for s in r["type"].split("/")):
            rep["dropped:plan_review_only"] += 1
            continue
        pid, basis = linker.link(r["address"], ["78232"], suffix_rule=cfg.get("suffix_rule", False))
        if pid and r["date"] in dates.get(pid, ()):
            rep["dropped:published_same_property_and_date"] += 1
            continue
        n = r["permit_number"].removeprefix("HP-PKT-")
        recs.append({"source": "hollywood-park-report", "jurisdiction": "Hollywood Park", "source_record_id": r["permit_number"],
                     "permit_number": n, "pid": pid, "rule": basis,
                     "fields": {"type": r["type"], "issued": r["date"], "page": r["page"]},
                     "source_http_request": request(r["source_url"])})
    return recs, rep


CONDO_LEGAL = re.compile(r"CONDO|TOWNHOME|TOWNHOUSE|TOWN HOME|TWNHM|\bTH\b|\bUNIT\b|COMMON|\bAPTS?\b|APARTMENT|VILLAS?\b|LOFTS?\b"
                         r"|\bPUD\b|REGIME|DECLARATION")


def unit_relinks(cfg, linker=None):
    """Permits already published on a condo/townhouse complex property whose address names one unit, linked also to
    that unit's own County property (the sender's unit rule; the Wake precedent, Atlas #227). The record is the
    published one, copied unchanged from the group it was published in (cfg group: one ZIP per property CID;
    cfg tables: its property_improvement.parquet), so both properties carry the identical record. Only links the
    sender marks published (pub); a number published on more than one property, or not found, is dropped.
    Also loaded as "published-moves" (cfg rule_prefix "move"): a published record moved to its right property; merge_pi
    --drop-published-permits removes it from the wrong one."""
    import pyarrow.parquet as pq
    rep, recs = collections.Counter(), []
    want = {}
    for r in map(json.loads, open(cfg["links"])):
        rep["rows"] += 1
        if not r["pub"]:
            rep["skipped:not_published"] += 1
            continue
        if r["rule"] in cfg.get("drop_rules", ()):  # e.g. situs-unit: failed its 30/30 hand check (part 6)
            rep[f"dropped:rule:{r['rule']}"] += 1
            continue
        want.setdefault(str(r["n"]), []).append(r)
    t = pq.read_table(os.path.join(cfg["tables"], "property_improvement.parquet"), columns=["permit_number", "property_cid"])
    where = collections.defaultdict(set)
    for n, pc in zip(t.column("permit_number").to_pylist(), t.column("property_cid").to_pylist()):
        if n is not None and str(n) in want:
            where[str(n)].add(pc)
    # group ZIP names are property CIDs only for properties of earlier parts (new ones are n-<seed>.zip):
    # find the ZIP by the property's parcel identifier (tables parcel.parquet -> index.jsonl of the group)
    par = pq.read_table(os.path.join(cfg["tables"], "parcel.parquet"), columns=["property_cid", "parcel_identifier"])
    pid_of = dict(zip(par.column("property_cid").to_pylist(), map(str, par.column("parcel_identifier").to_pylist())))
    zips = collections.defaultdict(list)
    for x in map(json.loads, open(cfg["index"])):
        zips[str(x["parcel_identifier"])].append(x["property_cid"] + ".zip")
    src_legal = None
    if cfg.get("county_property"):  # the source property must be a condo/townhouse complex by its legal description
        cp = pq.read_table(cfg["county_property"], columns=["parcel_identifier", "property_legal_description_text"]).to_pydict()
        src_legal = {str(p): l for p, l in zip(*cp.values())}
    for n, rows in sorted(want.items()):
        if len(where[n]) != 1:
            rep[f"dropped:published_on_{min(len(where[n]), 2)}_properties"] += len(rows)
            continue
        (pc,) = where[n]
        if src_legal is not None and not CONDO_LEGAL.search((src_legal.get(pid_of.get(pc)) or "").upper()):
            rep["dropped:source_not_condo_townhouse_by_legal"] += len(rows)  # the permit is not on a complex
            continue
        zs = zips.get(pid_of.get(pc), [])
        if len(zs) != 1:
            rep["dropped:published_property_zip_not_unique"] += len(rows)
            continue
        with zipfile.ZipFile(os.path.join(cfg["group"], zs[0])) as z:
            found = [json.loads(z.read(x)) for x in z.namelist() if "/property_improvement_" in x]
        found = [x for x in found if str(x.get("permit_number")) == n]
        if len(found) != 1:
            rep["dropped:record_not_found_once"] += len(rows)
            continue
        for r in rows:
            recs.append({"source": "published-copy", "jurisdiction": "Leon Valley" if r["src"] == "lv2124" else "San Antonio",
                         "source_record_id": n,
                         "permit_number": n, "pid": str(r["pid"]), "rule": f"{cfg.get('rule_prefix', 'unit')}:{r['src']}:{r['rule']}",
                         "fields": {"record": found[0], "published_property_cid": pc},
                         "source_http_request": found[0]["source_http_request"]})
    return recs, rep


PRESTAGED_KEYS = ("improvement_type", "improvement_action", "improvement_status", "application_received_date",
                  "permit_issue_date", "completion_date", "permit_required", "permit_number", "source_http_request")


def prestaged(cfg, linker=None):
    """Sets another thread already mapped to property_improvement (validated against the pinned class), each
    line {prop_id|bcad_prop_id, property_improvement, [counted]}. Lines with counted=false (jurisdictions
    left out of part 5) are dropped. Only the lexicon fields in PRESTAGED_KEYS are carried; contractor_type
    is null and request_identifier is set by set_rid.py, as for every other source."""
    rep, recs = collections.Counter(), []
    for s in cfg["files"]:
        f = os.path.expanduser(s["path"])
        if sha256(f) != s["sha256"]:
            rep[f"{s['source']}:sha256_mismatch"] += 1
            continue
        for line in (gzip.open(f, "rt") if f.endswith(".gz") else open(f)):
            r = json.loads(line)
            rep[f"{s['source']}:rows"] += 1
            if r.get("counted") is False:
                rep[f"{s['source']}:dropped:not_counted"] += 1
                continue
            pi = r["property_improvement"]
            recs.append({"source": "prestaged-pi", "jurisdiction": s["source"],
                         "source_record_id": pi["request_identifier"], "permit_number": pi.get("permit_number") or None,
                         "pid": str(r.get("prop_id") or r["bcad_prop_id"]), "rule": r.get("rule") or s["source"],
                         "fields": {"set": s["source"], "pi": {k: pi[k] for k in PRESTAGED_KEYS if k in pi}},
                         "source_http_request": pi["source_http_request"]})
    return recs, rep


def lytle_civicgov(cfg, linker=None):
    """City of Lytle CivicGov 4.0 Citizen Portal record pages (r=permits/view&id=N), building permits only, linked by the
    sender (lytle_link.py: the printed Parcel # is a County property id and the street agrees with its situs, or a unique
    numbered address in 78052 / the Lytle polygon). Each record page must match its receipt (HTTP 200); the request is
    that GET. Only issued rows (a Permit # printed and status Approved or Closed); contractor names are not copied."""
    rep, recs = collections.Counter(), []
    ok = {r["url"]: r["sha256"] for r in map(json.loads, open(cfg["receipts"])) if r.get("status") == 200}
    for r in map(json.loads, open(cfg["links"])):
        rep["rows"] += 1
        if r["status_class"] != "issued":
            rep[f"dropped:status:{r['status']}"] += 1
            continue
        f = os.path.join(cfg["data"], r["raw_file"])
        if ok.get(r["source_url"]) != r["sha256"] or not os.path.exists(f) or sha256(f) != r["sha256"]:
            rep["dropped:no_verified_page"] += 1
            continue
        recs.append({"source": "lytle-civicgov", "jurisdiction": "Lytle", "source_record_id": r["source_record_id"],
                     "permit_number": r["permit_number"], "pid": str(r["bcad_prop_id"]), "rule": r["rule"],
                     "fields": {"permit_type": r["permit_type"], "status": r["status"], "filed": r["file_date"]},
                     "source_http_request": {"method": "GET", "url": r["source_url"].split("?")[0],
                                             "multiValueQueryString": {k: [v] for k, v in urllib.parse.parse_qsl(r["source_url"].split("?")[1])}}})
    return recs, rep


LOADERS = {"tdhca": tdhca, "twdb": twdb, "sa-demolition": sa_demolition, "sa-row": sa_row, "olmos-park": olmos_park,
           "balcones-heights": balcones_heights, "china-grove": china_grove, "universal-city": universal_city,
           "leon-valley": leon_valley, "swq": swq, "mgo": mgo, "balcones-heights-packets": balcones_heights_packets,
           "china-grove-reports": china_grove_reports, "fire-marshal": fire_marshal, "unit-relinks": unit_relinks, "published-moves": unit_relinks,
           "converse-smartgov": converse_smartgov, "hollywood-park": hollywood_park,
           "prestaged": prestaged, "lytle-civicgov": lytle_civicgov}
