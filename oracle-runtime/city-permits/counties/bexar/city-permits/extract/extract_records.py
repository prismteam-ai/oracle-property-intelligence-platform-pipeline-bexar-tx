#!/usr/bin/env python3
"""Bexar suburban city permits: raw captures -> one raw permit record per line.

Sources (bexar-sources.yaml, permits.jurisdictions):
  smartgov      Converse, Universal City  PermitLandingPagePublic detail HTML (gzipped)
  leon-valley   Leon Valley               monthly MGO "Permit Totals" PDFs (3 layouts)
  cloudpermit   Balcones Heights          search-applications JSON response
  bexar-swq     Unincorporated Bexar      PW/SWQ_Permits ArcGIS query JSON

Output record (one JSON object per line):
  source, jurisdiction, source_record_id, source_http_request, capture_sha256,
  fields      {label: value} exactly as printed by the source (whitespace collapsed),
  withheld    labels present on the source but deliberately not carried
              (personal data: applicant e-mail and phone, owner names, owner
              mailing address),
  link_keys   {prop_id | geo_id | situs | point}: the identity the source itself prints.

No network. Run with `python3 -I`. Leon Valley needs pdfplumber.
"""
import argparse
import gzip
import hashlib
import html
import json
import os
import re
import sys
from html.parser import HTMLParser


def norm(s):
    s = re.sub(r"\s+", " ", html.unescape(s or "")).strip()
    return s or None


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ---------------------------------------------------------------- SmartGov --

class _Cells(HTMLParser):
    """Collect (class, text, href, aria-label) for every element with text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.items = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("br", "input", "img", "hr", "meta", "link"):
            return
        self.stack.append({"tag": tag, "cls": a.get("class") or "", "href": a.get("href"),
                           "aria": a.get("aria-label"), "text": [], "attrs": a})

    def handle_endtag(self, tag):
        while self.stack:
            el = self.stack.pop()
            txt = norm("".join(el["text"]))
            self.items.append({**el, "text": txt})
            if self.stack:
                self.stack[-1]["text"].append(" " + "".join(el["text"]) + " ")
            if el["tag"] == tag:
                break

    def handle_data(self, data):
        if self.stack:
            self.stack[-1]["text"].append(data)


SMARTGOV_DATES = ["Created", "Submitted", "Approved", "Issued", "Closed", "Application Expires"]


def smartgov_container(page):
    i = page.find('<form id="_form_')
    j = page.find("<footer", i)
    if i < 0 or j < 0:
        raise ValueError("SmartGov data container not found")
    body = page[i:j]
    return re.sub(r"<script\b.*?</script>|<style\b.*?</style>", "", body, flags=re.S)


def parse_smartgov(page):
    c = smartgov_container(page)
    fields = {}

    def first(pattern, flags=re.S):
        m = re.search(pattern, c, flags)
        return norm(re.sub(r"<[^>]+>", " ", m.group(1))) if m else None

    fields["Record Type"] = first(r'class="case-header-title[^"]*"[^>]*>(.*?)</td>')
    fields["Module"] = first(r'class="case-header-field-label"[^>]*colspan="2"[^>]*>(.*?)</td>')
    fields["Reference Number"] = first(r'aria-label="Reference number"[^>]*>(.*?)</td>')
    rec = re.search(r'aria-label="Record number"[^>]*>\s*<span[^>]*>(.*?)</span>\s*<div[^>]*status-badge[^>]*>(.*?)</div>', c, re.S)
    if rec:
        fields["Record Number"] = norm(rec.group(1))
        fields["Status"] = norm(rec.group(2))
    fees = re.search(r'landing-page-payment-container[^>]*>(.*?)</div>', c, re.S)
    if fees:
        fields["Current Fees"] = norm(re.sub(r"<[^>]+>", "", fees.group(1)))
    # Project information free text (instructions printed by the city on the record type)
    proj = re.search(r'id="section_ProjectSection_panel"[^>]*>\s*<div class="landing-page-section-div">(.*?)<div class="alerts-container', c, re.S)
    if proj:
        txt = norm(re.sub(r"<[^>]+>", " ", proj.group(1)))
        if txt:
            fields["Project Information"] = txt
    left = re.search(r'case-main-section-table-left.*?</table>', c, re.S)
    if left:
        vals = [norm(re.sub(r"<[^>]+>", " ", v)) for v in re.findall(r'class="project-section-field-value"[^>]*>(.*?)</td>', left.group(0), re.S)]
        vals = [v for v in vals if v]
        # layout: street, "Parcel", city/state/zip, parcel number (may be absent)
        loc = [v for v in vals if v != "Parcel"]
        if loc:
            fields["Location Line 1"] = loc[0]
        if len(loc) > 1:
            fields["Location Line 2"] = loc[1]
        if len(loc) > 2:
            fields["Parcel"] = loc[2]
        link = re.search(r'href="([^"]*/Parcels/ParcelDetail/Index/[0-9a-f-]+)"', left.group(0))
        if link:
            fields["Parcel Detail URL"] = link.group(1)
    for label in SMARTGOV_DATES:
        m = re.search(r'project-section-field-label[^"]*">\s*' + re.escape(label) + r'\s*</td>\s*<td class="project-section-field-value">(.*?)</td>', c, re.S)
        if m:
            v = norm(re.sub(r"<[^>]+>", " ", m.group(1)))
            fields[label] = None if v in (None, "- -", "-") else v
    notes = re.findall(r'<label class="note-label">(.*?)</label>\s*<div[^>]*>(.*?)</div>', c, re.S)
    for n, (lab, val) in enumerate(notes):
        fields[f"Note {norm(lab).rstrip(':')} {n // 3 + 1}"] = norm(re.sub(r"<[^>]+>", " ", val))
    att = re.findall(r'class="note-attachment-link"[^>]*>(.*?)</a>', c, re.S)
    if att:
        fields["Note Attachments"] = "; ".join(norm(a) for a in att)
    withheld = []
    contacts = re.findall(r'<span class="contact-name">(.*?)</span>.*?<span class="contact-role">(.*?)</span>', c, re.S)
    for n, (name, role) in enumerate(contacts, 1):
        role = norm(role)
        if role and "owner" in role.lower():
            withheld.append(f"Contact {n} ({role})")  # owner of record: personal data
            continue
        fields[f"Contact {n} Name"] = norm(name)
        fields[f"Contact {n} Role"] = role
    return {k: v for k, v in fields.items() if v is not None}, withheld


def smartgov_records(sample_dir):
    for rid in sorted(os.listdir(sample_dir)):
        d = os.path.join(sample_dir, rid)
        receipt_path = os.path.join(d, "receipt.json")
        if not os.path.isfile(receipt_path):
            continue
        receipt = json.load(open(receipt_path))
        page = gzip.open(os.path.join(d, "detail.html.gz")).read().decode("utf-8")
        if hashlib.sha256(page.encode()).hexdigest() != receipt["sha256"]:
            raise ValueError(f"{rid}: capture digest differs from receipt")
        fields, withheld = parse_smartgov(page)
        if "Record Number" not in fields or "Location Line 1" not in fields:
            raise ValueError(f"{rid}: readiness condition failed (Record Number + Location)")
        parcel = fields.get("Parcel")
        keys = {"situs": fields.get("Location Line 1"), "situs_city_line": fields.get("Location Line 2")}
        if parcel and re.fullmatch(r"\d{5}-\d{3}-\d{4}", parcel):
            keys["geo_id"] = parcel
        elif parcel and re.fullmatch(r"\d+", parcel):
            keys["prop_id"] = parcel
        yield {
            "source": "smartgov",
            "jurisdiction": receipt["jurisdiction"],
            "source_record_id": rid,
            "source_http_request": receipt["source_http_request"],
            "capture_sha256": receipt["sha256"],
            "fields": fields,
            "withheld": withheld,
            "link_keys": {k: v for k, v in keys.items() if v},
        }


# ------------------------------------------------------------- Leon Valley --

LV_COLUMNS = {
    # header word sequence -> column name
    "Project": "Project", "Project Type": "Project Type", "Business Name": "Business Name",
    "Applicant Email": "Applicant Email", "Phone": "Applicant Phone", "Address": "Address",
    "Status": "Status", "Created": "Created", "Total Fees": "Total Fees",
}
LV_PII = {"Applicant Email", "Applicant Phone"}
PROJECT_RE = re.compile(r"^\d{4}-\d{3,5}$")


def _lv_header(words):
    """Column centers from the header row of page 1."""
    top = next(w["top"] for w in words if w["text"] == "Status")
    row = sorted([w for w in words if abs(w["top"] - top) < 12], key=lambda w: w["x0"])
    cols = []
    i = 0
    while i < len(row):
        w = row[i]
        two = (w["text"] + " " + row[i + 1]["text"]) if i + 1 < len(row) else None
        if two in LV_COLUMNS and row[i + 1]["x0"] - w["x1"] < 8:
            cols.append((LV_COLUMNS[two], (w["x0"] + row[i + 1]["x1"]) / 2)); i += 2; continue
        if w["text"] in LV_COLUMNS:
            cols.append((LV_COLUMNS[w["text"]], (w["x0"] + w["x1"]) / 2))
        elif w["text"].startswith("To") and "Total Fees" not in dict(cols):  # garbled "To1t1a/l3 F0e/2e0s22"
            cols.append(("Total Fees", (w["x0"] + row[-1]["x1"]) / 2)); break
        i += 1
    names = dict(cols)
    # layout-A vertical "C r e a t e d" header
    vert = [w for w in words if w["text"] in ("C", "r", "e", "a", "t", "d") and abs(w["x0"] - 421) < 4]
    if "Created" not in names and len(vert) >= 5:
        cols.append(("Created", (vert[0]["x0"] + vert[0]["x1"]) / 2))
    if "Applicant Email" in names and "Applicant Phone" not in names:
        phone = next((w for w in words if w["text"] == "Phone" and w["top"] > top - 2), None)
        if phone:
            cols.append(("Applicant Phone", (phone["x0"] + phone["x1"]) / 2))
    return sorted(cols, key=lambda c: c[1]), top


def _fragments(words, gap=5.0):
    lines = {}
    for w in words:
        lines.setdefault(round(w["top"]), []).append(w)
    frags = []
    for top in sorted(lines):
        ws = sorted(lines[top], key=lambda w: w["x0"])
        cur = [ws[0]]
        for w in ws[1:]:
            if w["x0"] - cur[-1]["x1"] <= gap:
                cur.append(w)
            else:
                frags.append(cur); cur = [w]
        frags.append(cur)
    return [{"text": " ".join(w["text"] for w in f), "x0": f[0]["x0"], "x1": f[-1]["x1"],
             "top": min(w["top"] for w in f)} for f in frags]


def _split_typed(frag, cols):
    """Split a fragment that spans typed columns (phone|address, status|date|fee)."""
    parts = re.split(r"(\(\d{3}\) \d{3}-\d{4}|\b\d{1,2}/\d{1,2}/\d{4}\b|\$[\d,]+\.\d{2})", frag["text"])
    parts = [p.strip() for p in parts if p and p.strip()]
    if len(parts) == 1:
        return [frag]
    # distribute proportionally along x
    total = sum(len(p) for p in parts) or 1
    out, x = [], frag["x0"]
    for p in parts:
        w = (frag["x1"] - frag["x0"]) * len(p) / total
        out.append({"text": p, "x0": x, "x1": x + w, "top": frag["top"]}); x += w
    return out


def _column(frag, cols):
    t = frag["text"]
    names = [c[0] for c in cols]
    if re.fullmatch(r"\$[\d,]+\.\d{2}", t):
        return "Total Fees"
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", t) and "Created" in names:
        return "Created"
    if re.fullmatch(r"\(\d{3}\) \d{3}-\d{4}", t) and "Applicant Phone" in names:
        return "Applicant Phone"
    if "@" in t and "Applicant Email" in names:
        return "Applicant Email"
    center = (frag["x0"] + frag["x1"]) / 2
    return min(cols, key=lambda c: abs(c[1] - center))[0]


def parse_leon_valley(path):
    import pdfplumber
    records, meta = [], {}
    with pdfplumber.open(path) as pdf:
        first = pdf.pages[0].extract_words()
        cols, _ = _lv_header(first)
        names = [c[0] for c in cols]
        meta["layout"] = "B-business-contact" if "Business Name" in names else ("A2-created" if any(w["text"] == "from" for w in first) else "A1-no-created")
        gen = re.search(r"Generated (\S+ \S+ [AP]M)", pdf.pages[0].extract_text() or "")
        meta["generated"] = gen.group(1) if gen else None
        per = re.search(r"Created from (\S+) to\s+(\S+)", " ".join((p.extract_text() or "") for p in pdf.pages[:2]))
        meta["period"] = [per.group(1), per.group(2)] if per else None
        for pno, page in enumerate(pdf.pages, 1):
            words = page.extract_words()
            # Row bands come from the report's own ruling lines (table rows);
            # each data row holds exactly one project number.
            rows = [r.bbox for t in page.find_tables() for r in t.rows]
            frags = []
            for f in _fragments(words):
                frags.extend(_split_typed(f, cols))
            anchors = sorted([f for f in frags if PROJECT_RE.match(f["text"]) and f["x0"] < 80], key=lambda f: f["top"])
            for i, a in enumerate(anchors):
                band = [r for r in rows if r[1] - 1 <= a["top"] <= r[3] + 1]
                if len(band) != 1:
                    raise ValueError(f"{path} p{pno}: project {a['text']} not in exactly one table row")
                lo, hi = band[0][1] - 1, band[0][3] + 1
                cells = {}
                for f in sorted(frags, key=lambda f: (f["top"], f["x0"])):
                    if f is a or not (lo <= f["top"] < hi):
                        continue
                    cells.setdefault(_column(f, cols), []).append(f["text"])
                rec = {"Project": a["text"]}
                for k, v in cells.items():
                    if k == "Project":
                        continue
                    joined = " ".join(v)
                    if k == "Applicant Email":
                        joined = joined.replace(" ", "")
                    rec[k] = norm(joined)
                rec["_page"] = pno
                records.append(rec)
    return records, meta


def leon_valley_records(sample_dir, seed_csv):
    urls = {}
    for line in open(seed_csv, encoding="utf-8").read().splitlines()[1:]:
        rid, url = line.strip().split(",", 1)
        urls[rid] = url.strip()
    for name in sorted(os.listdir(sample_dir)):
        if not name.endswith(".pdf"):
            continue
        rid = name[:-4]
        url = urls.get(rid) or "https://www.leonvalleytexas.gov/sites/default/files/fileattachments/planning_amp_zoning/page/2313/" + name
        path = os.path.join(sample_dir, name)
        digest = sha256_file(path)
        rows, meta = parse_leon_valley(path)
        for r in rows:
            withheld = [k for k in LV_PII if k in r]
            fields = {k: v for k, v in r.items() if k not in LV_PII and not k.startswith("_") and v}
            fields["Report Generated"] = meta["generated"]
            if meta["period"]:
                fields["Report Period"] = " to ".join(meta["period"])
            yield {
                "source": "leon-valley-pdf",
                "jurisdiction": "leon-valley",
                "source_record_id": fields["Project"],
                "source_http_request": {"method": "GET", "url": url},
                "capture_sha256": digest,
                "capture_name": name,
                "layout": meta["layout"],
                "pdf_page": r["_page"],
                "fields": fields,
                "withheld": sorted(withheld),
                "link_keys": {"situs": fields.get("Address")},
            }


# ------------------------------------------------------------- Cloudpermit --

def cloudpermit_records(sample_dir):
    # Plain-JSON POST (content-type application/json): the same public search the
    # portal sends as transit+json, in a form the lexicon's source_http_request can state.
    path = os.path.join(sample_dir, "search-applications.json")
    receipt = json.load(open(os.path.join(sample_dir, "search-applications.receipt.json")))
    digest = sha256_file(path)
    if digest != receipt["sha256"]:
        raise ValueError("cloudpermit capture digest differs from receipt")
    data = json.load(open(path))
    if data.get("total-count") != len(data.get("results", [])):
        raise ValueError("cloudpermit: result page does not hold the full total-count")
    for r in data["results"]:
        def names(key):
            v = r.get(key)
            return "; ".join(x.get("localized-string/text") for x in v) if v else None
        loc = r.get("location") or {}
        fields = {
            "Record No": r.get("workspace/municipal-case-id"),
            "Application Id": r.get("id"),
            "Permit Type": r.get("workspace/permit-type"),
            "Category": names("category-names"),
            "Subcategory": names("application/subcategory-names") or names("application/permit-subcategory-names"),
            "Work Type": names("application/work-type-names"),
            "Work Target": names("application/work-target-names"),
            "Project Name": r.get("project/name"),
            "Address": r.get("address/full-address"),
            "Property Id": r.get("property/id"),
            "Municipality Number": r.get("municipality/number"),
            "State": r.get("domain/state"),
            "Entity Type": r.get("entity/type"),
            "Created": r.get("created"),
            "Submitted": r.get("submitted"),
            "Location": json.dumps(loc.get("coordinates")) if loc.get("coordinates") else None,
        }
        known = {"workspace/municipal-case-id", "id", "workspace/permit-type", "category-names",
                 "application/work-type-names", "application/work-target-names", "project/name",
                 "address/full-address", "property/id", "municipality/number", "domain/state",
                 "entity/type", "created", "submitted", "location"}
        for k, v in r.items():  # never drop an unrecognised source key
            if k not in known and not k.endswith("subcategory-names"):
                fields["Other " + k] = json.dumps(v) if not isinstance(v, str) else v
            elif k.endswith("subcategory-names") and not fields.get("Subcategory"):
                fields["Subcategory"] = names(k)
        yield {
            "source": "cloudpermit",
            "jurisdiction": "balcones-heights",
            "source_record_id": r.get("id"),
            "source_http_request": receipt["source_http_request"],
            "capture_sha256": digest,
            "fields": {k: v for k, v in fields.items() if v not in (None, "")},
            "withheld": [],
            "link_keys": {k: v for k, v in {"prop_id": r.get("property/id"), "situs": r.get("address/full-address")}.items() if v},
        }


# --------------------------------------------------------------------- SWQ --

def swq_records(sample_dir, limit_ids=None):
    path = os.path.join(sample_dir, "swq-all.json")
    receipt = json.load(open(os.path.join(sample_dir, "swq-all.receipt.json")))
    digest = sha256_file(path)
    if digest != receipt["sha256"]:
        raise ValueError("swq capture digest differs from receipt")
    data = json.load(open(path))
    for f in data["features"]:
        a = f["attributes"]
        if limit_ids and str(a["OBJECTID"]) not in limit_ids:
            continue
        fields = {k: v for k, v in a.items() if v not in (None, "") and k != "PROPERTY_OWNER_ADDRESS"}
        withheld = ["PROPERTY_OWNER_ADDRESS"] if a.get("PROPERTY_OWNER_ADDRESS") else []
        g = f.get("geometry") or {}
        if "x" in g:
            fields["SHAPE"] = json.dumps([g["x"], g["y"]])
        yield {
            "source": "bexar-swq",
            "jurisdiction": "unincorporated-bexar",
            "source_record_id": str(a["OBJECTID"]),
            "source_http_request": receipt["source_http_request"],
            "capture_sha256": digest,
            "fields": fields,
            "withheld": withheld,
            "link_keys": {"point": [g["x"], g["y"]]} if "x" in g else {},
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", required=True, help="capture root with smartgov/ leon-valley/ cloudpermit/ swq/")
    ap.add_argument("--leon-valley-seed", required=True)
    ap.add_argument("--swq-ids", default="", help="comma-separated OBJECTIDs to keep (sample)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    n = {}
    with open(a.out, "w") as out:
        gens = [smartgov_records(os.path.join(a.samples, "smartgov")),
                leon_valley_records(os.path.join(a.samples, "leon-valley"), a.leon_valley_seed),
                cloudpermit_records(os.path.join(a.samples, "cloudpermit")),
                swq_records(os.path.join(a.samples, "swq"), set(filter(None, a.swq_ids.split(","))))]
        for g in gens:
            for r in g:
                out.write(json.dumps(r, sort_keys=True) + "\n")
                n[r["source"]] = n.get(r["source"], 0) + 1
    print(json.dumps(n))


if __name__ == "__main__":
    sys.exit(main())
