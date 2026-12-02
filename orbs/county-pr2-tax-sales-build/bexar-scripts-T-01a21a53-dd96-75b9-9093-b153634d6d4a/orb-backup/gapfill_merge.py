#!/usr/bin/env python3
"""Gap fill step 2: add the staged gap sales (Clerk legal / grantee deeds, TDHCA MH transfers) and the 4 UDI accounts'
BCAD 2026 tax to the unpacked #197 property ZIPs, in the Clerk handler's and BCAD transform's own file shapes.

* Clerk deeds: each staged instrument is looked up in the Clerk results pages (bexar-clerk-pages.tgz) and written as
  clerk-handler.zip's handler.js writes a linked row: sales_history (instrument date, Trustee sale type), deed
  (instrument, book/volume/page, deed type from the OCR title), file (Clerk doc URL) and grantee person/company, all
  with the results-page request (recordedDateRange = the page's recorded day, its offset). Titles and party names go
  through handler.js itself (gapfill_classify.mjs).
* TDHCA: sales_history (sale date) with the exact download_title_count.jsp POST of the sale's six-month window as the
  request; the buyer as person/company when unambiguous. No price, no deed (TDHCA records no instrument).
* UDI tax: the BCAD transform (vendor/bcad/transforms/data_extractor.js) is run on the staged 2026 detail capture and
  only its tax, tax_jurisdiction and tax_exemption files and their relationships are kept.
Every new sale or tax gets property_has_sales_history / property_has_tax from the property, as the merge does.
usage: gapfill_merge.py <zips in> <pages dir> <staged dir> <out dir>   (writes <out dir>/zips, report.json)
"""
import collections, datetime, glob, gzip, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse, zipfile

ZIP_TIME = (1980, 1, 1, 0, 0, 0)
COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
HERE = os.path.dirname(os.path.abspath(__file__))
HANDLER = os.path.expanduser("~/gapfill/clerk-handler/handler.mjs")
BCAD_X = os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/bcad/transforms/data_extractor.js")
DOC_URL = "https://bexar.tx.publicsearch.us/doc/"
TDHCA_URL = "https://mhweb.tdhca.state.tx.us/mhweb/download_title_count.jsp"
zin, pages_dir, staged, out = sys.argv[1:5]
jl = lambda p: [json.loads(l) for l in open(p) if l.strip()]


def clerk_req(page):
    day, off = re.match(r"(\d{8})-o(\d+)\.json\.gz$", os.path.basename(page)).groups()
    return {"method": "GET", "url": "https://bexar.tx.publicsearch.us/results",
            "multiValueQueryString": {"department": ["RP"], "docTypes": ["DEED"], "limit": ["250"], "offset": [off],
                                      "recordedDateRange": [f"{day},{day}"], "searchType": ["advancedSearch"]}}


def tdhca_req(date):
    y, m = int(date[:4]), int(date[5:7])
    fr, to = ("01", "06") if m <= 6 else ("07", "12")
    form = dict(status="ACTORCAN", date="sale", frmonth=fr, fryear=str(y), tomonth=to, toyear=str(y), filesize="large",
                county="BEXAR", section="ALL", wind="ALL", newused="ALL", submit="Submit")
    return {"method": "POST", "url": TDHCA_URL, "headers": {"content-type": "application/x-www-form-urlencoded"},
            "body": urllib.parse.urlencode(form)}


def iso_mdy(s):  # handler.js isoDate
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", (s or "").strip())
    if not m or (m[3] == "1900" and m[1] == "1" and m[2] == "1"):
        return None
    return f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}"


# ---------- staged rows ----------
clerk = collections.defaultdict(list)
for f in ("sales_clerk_legal.jsonl", "sales_clerk_grantee.jsonl"):
    for r in jl(os.path.join(staged, f)):
        clerk[r["request_identifier"]].append(r)
tdhca = {r["request_identifier"]: r for r in jl(os.path.join(staged, "sales_mh_tdhca.jsonl"))}
udi = {os.path.basename(p)[5:-5]: json.load(open(p)) for p in glob.glob(os.path.join(staged, "tax_udi", "bcad_*.json"))}

# ---------- Clerk rows for the staged instruments ----------
want = {r["instrument_number"] for rs in clerk.values() for r in rs}
found = {}
for page in sorted(glob.glob(os.path.join(pages_dir, "**", "*.json.gz"), recursive=True)):
    data = json.load(gzip.open(page))["payload"]["data"]["byHash"]
    for row in data.values():
        n = str(row.get("docNumber") or "")
        if n in want and row.get("docType") == "DEED" and n not in found:
            found[n] = (row, page)
missing = sorted(want - set(found))
if missing:
    sys.exit(f"{len(missing)} staged instruments not in the Clerk pages: {missing[:10]}")

# ---------- classification by handler.js ----------
ordered = sorted(found)
grantees = [p["name"] for n in ordered for p in found[n][0].get("parties") or [] if p.get("type") == "grantee" and p.get("name")]
buyers = [tdhca[k]["buyer"] for k in sorted(tdhca)]
res = json.loads(subprocess.run(["node", os.path.join(HERE, "gapfill_classify.mjs"), HANDLER], check=True, capture_output=True,
                                input=json.dumps({"titles": [found[n][0].get("ocrText") for n in ordered], "clerk": grantees,
                                                  "tdhca": buyers}).encode()).stdout)
title_of = dict(zip(ordered, res["titles"]))
party_of = dict(zip(grantees, res["clerk"]))
buyer_of = dict(zip(buyers, res["tdhca"]))


def person(cls, req, rid):
    return {"birth_date": None, "first_name": cls["first"], "last_name": cls["last"], "middle_name": cls["middle"],
            "prefix_name": None, "suffix_name": cls["suffix"], "us_citizenship_status": None, "veteran_status": None,
            "source_http_request": req, "request_identifier": rid}


def company(cls, req, rid):
    return {"name": cls["name"], "sunbiz_document_number": None, "source_http_request": req, "request_identifier": rid}


def udi_tax(rid, d, seed_files):
    """Run the BCAD transform on the staged 2026 detail; keep its tax files."""
    t = tempfile.mkdtemp(prefix="udi-")
    try:
        req = {"method": "GET", "multiValueQueryString": {"PropertyId": [rid], "Year": ["2026"]},
               "url": "https://hgo.harrisgovern.com/bexar/api/property/property-details/property-detail-data"}
        json.dump({"detail_2026": {"source_http_request": req, "response": d["detail"]}}, open(f"{t}/input.json", "w"))
        for name, o in seed_files.items():
            json.dump(o, open(f"{t}/{name}.json", "w"))
        shutil.copy(BCAD_X, f"{t}/data_extractor.js")
        for m in glob.glob(os.path.join(os.path.dirname(BCAD_X), "*Mapping.js")):
            shutil.copy(m, t)
        p = subprocess.run(["node", "data_extractor.js"], cwd=t, capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(f"bcad transform {rid}: {p.stderr[-500:]}")
        files = {os.path.basename(f)[:-5]: json.load(open(f)) for f in glob.glob(f"{t}/data/*.json")}
        keep = {k: v for k, v in files.items() if re.match(r"tax_(\d{4}|jurisdiction_\d+|exemption_)", k)}
        rels = {k: v for k, v in files.items() if re.match(r"relationship_(tax_has_tax_jurisdiction|tax_jurisdiction_has_tax_exemption)_\d+$", k)}
        return keep, rels, p.stderr.strip()
    finally:
        shutil.rmtree(t)


# ---------- merge ----------
os.makedirs(f"{out}/zips", exist_ok=True)
rep = collections.Counter()
reasons = collections.Counter()
date_diff = []
changed = sorted(set(clerk) | set(tdhca) | set(udi))
for rid in changed:
    zp = os.path.join(zin, f"{rid}.zip")
    with zipfile.ZipFile(zp) as z:
        files = {n[5:]: json.loads(z.read(n)) for n in z.namelist() if n.startswith("data/")}
    root = files[COUNTY + ".json"]
    rel = root["relationships"]
    ref = lambda link: link["/"][2:]
    links = lambda v: v if isinstance(v, list) else [v]
    prop = ref(files[ref(links(rel["property_has_address"])[0])]["from"])[:-5]
    assert "property_type" in files[prop + ".json"] and files[prop + ".json"]["parcel_identifier"] == rid, rid

    new = {}
    def add(name, obj):
        assert name not in files and name not in new, name
        new[name] = obj
    def link(key, a, b, name=None):
        name = name or f"gap_relationship_{key}_{sum(1 for k in new if k.startswith(f'gap_relationship_{key}_')) + 1}"
        add(name + ".json", {"from": {"/": f"./{a}.json"}, "to": {"/": f"./{b}.json"}})
        rel[key] = links(rel.get(key, [])) + [{"/": f"./{name}.json"}]

    n = 0
    for r in clerk.get(rid, []):
        row, page = found[r["instrument_number"]]
        req = clerk_req(page); n += 1; sh = f"gap_sales_history_{n}"
        t = title_of[r["instrument_number"]]
        sale = {"ownership_transfer_date": iso_mdy(row.get("instrumentDate")), "source_http_request": req, "request_identifier": rid}
        if sale["ownership_transfer_date"] != r["ownership_transfer_date"]:
            date_diff.append([rid, r["instrument_number"], r["ownership_transfer_date"], sale["ownership_transfer_date"]])
        if t and re.search(r"SUBSTITUTE\s+TRUSTEE", t["text"]):
            sale["sale_type"] = "TrusteeNonJudicialForeclosureSale"
        add(sh + ".json", sale)
        deed = {"source_http_request": req, "instrument_number": str(row["docNumber"])}
        if row.get("bookVolumePage") and row["bookVolumePage"] != "--/--/--":
            for k in ("book", "volume", "page"):
                if row.get(k):
                    deed[k] = str(row[k])
        if t:
            deed["deed_type"] = t["deedType"]
        deed["request_identifier"] = rid
        add(f"gap_deed_{n}.json", deed)
        link("sales_history_has_deed", sh, f"gap_deed_{n}")
        add(f"gap_file_{n}.json", {"document_type": t["docType"] if t else "ConveyanceDeed", "file_format": None,
                                   "name": f"Bexar County Clerk {row['docType']} {row['docNumber']}",
                                   "original_url": f"{DOC_URL}{row['docId']}", "ipfs_url": None,
                                   "source_http_request": req, "request_identifier": rid})
        link("deed_has_file", f"gap_deed_{n}", f"gap_file_{n}")
        pi = ci = 0
        for party in row.get("parties") or []:
            if party.get("type") != "grantee" or not party.get("name"):
                continue
            cls = party_of[party["name"]]
            if cls["kind"] == "person":
                pi += 1; add(f"gap_person_{n}_{pi}.json", person(cls, req, rid)); link("sales_history_has_person", sh, f"gap_person_{n}_{pi}")
            elif cls["kind"] == "company":
                ci += 1; add(f"gap_company_{n}_{ci}.json", company(cls, req, rid)); link("sales_history_has_company", sh, f"gap_company_{n}_{ci}")
            else:
                reasons["clerk " + cls.get("reason", cls["kind"])] += 1
        link("property_has_sales_history", prop, sh)
        rep["clerk_sales"] += 1
    if rid in tdhca:
        r = tdhca[rid]; req = tdhca_req(r["ownership_transfer_date"]); n += 1; sh = f"gap_sales_history_{n}"
        add(sh + ".json", {"ownership_transfer_date": r["ownership_transfer_date"], "source_http_request": req, "request_identifier": rid})
        pi = ci = 0
        for cls in buyer_of[r["buyer"]]:
            if cls["kind"] == "person":
                pi += 1; add(f"gap_person_{n}_{pi}.json", person(cls, req, rid)); link("sales_history_has_person", sh, f"gap_person_{n}_{pi}")
            elif cls["kind"] == "company":
                ci += 1; add(f"gap_company_{n}_{ci}.json", company(cls, req, rid)); link("sales_history_has_company", sh, f"gap_company_{n}_{ci}")
            else:
                reasons["tdhca " + cls.get("reason", cls["kind"])] += 1
        rep["tdhca_buyer_mapped" if pi or ci else "tdhca_buyer_unmapped"] += 1
        rep["tdhca_persons"] += pi; rep["tdhca_companies"] += ci
        link("property_has_sales_history", prop, sh)
        rep["tdhca_sales"] += 1
    if rid in udi:
        seed = files[ref(files[SEED + ".json"]["relationships"]["address_has_parcel"])]
        # UDI children were published from the GIS layer (request_identifier BCAD<id>-OID<n>), which the BCAD
        # transform rejects against the detail's PropertyId; its tax entities carry the BCAD request's own id.
        seed_files = {"address": files[ref(seed["from"])], "parcel": {**files[ref(seed["to"])], "request_identifier": rid}}
        keep, rels, warn = udi_tax(rid, udi[rid], seed_files)
        if warn:
            rep[f"udi_warn {rid}: {warn}"] += 1
        for k, v in keep.items():
            add(f"gap_{k}.json", v)
        for k, v in rels.items():
            key = re.match(r"relationship_(.+)_\d+$", k)[1]
            link(key, "gap_" + ref(v["from"])[:-5], "gap_" + ref(v["to"])[:-5])
        for k in sorted(keep):
            if re.match(r"tax_\d{4}$", k):
                link("property_has_tax", prop, "gap_" + k); rep["udi_tax_years"] += 1
        rep["udi_properties"] += 1

    files.update(new)
    with zipfile.ZipFile(f"{out}/zips/{rid}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(zipfile.ZipInfo(f"data/{name}", ZIP_TIME), json.dumps(files[name], indent=2), zipfile.ZIP_DEFLATED)
    rep["properties"] += 1

report = {"counts": dict(rep), "unmapped_parties": dict(reasons), "clerk_instruments": len(found),
          "date_differs_from_staged": date_diff}
json.dump(report, open(f"{out}/report.json", "w"), indent=1)
print(json.dumps({k: v for k, v in report.items() if k != "date_differs_from_staged"} | {"date_diffs": len(date_diff)}, indent=1))
