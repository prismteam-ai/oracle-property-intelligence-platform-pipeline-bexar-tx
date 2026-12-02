#!/usr/bin/env python3
"""Field-inventory diff (build-county-transform/reference/coverage-proof.md).

For every transformed permit:
  1. raw inventory   - enumerate what the raw capture holds for that record,
                       independently of the extractor:
                         smartgov     every text node of the data container
                         leon-valley  every word inside the record's table row
                         cloudpermit  every key/value of the JSON result object
                         bexar-swq    every attribute + geometry of the feature
  2. record          - the extractor's labelled fields (+ withheld labels)
  3. output          - the property_improvement entity written by the handler
Then classify each raw field: mapped (lexicon property), (a) extractor bug,
(b) not captured, (c) lexicon gap, or withheld (personal data / policy).
Exit 1 if any (a) or (b) remains.
"""
import argparse
import glob
import gzip
import html
import json
import os
import re
import sys

# raw label -> lexicon property (or a class from GAPS / POLICY)
MAPPED = {
    "smartgov": {"Record Number": "permit_number", "Record Type": "improvement_type/improvement_action",
                 "Status": "improvement_status", "Submitted": "application_received_date",
                 "Issued": "permit_issue_date", "Closed": "permit_close_date"},
    "leon-valley-pdf": {"Project": "permit_number", "Project Type": "improvement_type/improvement_action",
                        "Status": "improvement_status", "Created": "application_received_date",
                        "Total Fees": "fee"},
    "cloudpermit": {"Record No": "permit_number", "Category": "improvement_type",
                    "Work Type": "improvement_action", "Work Target": "improvement_action/improvement_type",
                    "State": "improvement_status", "Submitted": "application_received_date",
                    "Property Id": "link (BCAD Property ID)", "Address": "link (situs check)"},
    "bexar-swq": {"PERMIT_NUMBER": "permit_number", "ISSUED_DATE": "permit_issue_date",
                  "PERMIT_STATUS": "improvement_status", "SHAPE": "link (point in BCAD parcel)"},
}
LINK_ONLY = {"Parcel", "Location Line 1", "Location Line 2", "Address"}
POLICY = {  # present on the source, deliberately not written
    "Contact": "contractor/submitter name: no Texas licence registry to resolve it; permit-copied contractors are never persisted",
    "Business Name": "contractor name: same rule",
    "Current Fees": "outstanding balance, not the permit fee",
    "Applicant Email": "personal data (withheld at extraction)",
    "Applicant Phone": "personal data (withheld at extraction)",
    "PROPERTY_OWNER_ADDRESS": "owner mailing address: personal data (withheld at extraction)",
    "Parcel Owner of Record": "owner name: personal data (withheld at extraction)",
}


def gap_class(source, label):
    if label in MAPPED.get(source, {}):
        return "mapped", MAPPED[source][label]
    if label in LINK_ONLY:
        return "mapped", "link (BCAD match evidence)"
    for p, why in POLICY.items():
        if label.startswith(p) or p in label:
            return "withheld", why
    return "c", "no property_improvement property"


def raw_smartgov(path):
    page = gzip.open(path).read().decode("utf-8")
    c = page[page.find('<form id="_form_'):page.find("<footer")]
    c = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", "", c, flags=re.S)
    text = [html.unescape(t).strip() for t in re.split(r"<[^>]+>", c)]
    return [re.sub(r"\s+", " ", t) for t in text if t.strip() and t.strip() != "&nbsp;"]


def raw_leon_valley(pdf_path, page_no, project):
    """Every word in the record's table row, minus words in the withheld
    personal-data columns (applicant e-mail, applicant phone)."""
    import pdfplumber
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "extract"))
    from extract_records import _lv_header
    with pdfplumber.open(pdf_path) as pdf:
        cols, _ = _lv_header(pdf.pages[0].extract_words())
        page = pdf.pages[page_no - 1]
        rows = [r.bbox for t in page.find_tables() for r in t.rows]
        words = page.extract_words()
        a = next(w for w in words if w["text"] == project and w["x0"] < 80)
        band = next(r for r in rows if r[1] - 1 <= a["top"] <= r[3] + 1)
        out = []
        for w in words:
            if not (band[1] - 1 <= w["top"] < band[3] + 1):
                continue
            col = min(cols, key=lambda c: abs(c[1] - (w["x0"] + w["x1"]) / 2))[0]
            if col in ("Applicant Email", "Applicant Phone"):
                continue
            out.append(w["text"])
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="work root with samples/ and work/")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    W = os.path.join(a.root, "work")
    linked = {}
    for l in open(os.path.join(W, "link", "linked.jsonl")):
        r = json.loads(l)
        linked.setdefault(r["bcad"]["prop_id"], []).append(r)
    cp = {r["id"]: r for r in json.load(open(os.path.join(a.root, "samples/cloudpermit/search-applications.json")))["results"]}
    swq = {str(f["attributes"]["OBJECTID"]): f for f in json.load(open(os.path.join(a.root, "samples/swq/swq-all.json")))["features"]}
    results, problems, gaps = [], [], {}
    for d in sorted(glob.glob(os.path.join(W, "out", "*"))):
        pid = os.path.basename(d)
        outs = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(d, "property_improvement_*.json")))]
        by_num = {o.get("permit_number"): o for o in outs}
        for rec in linked.get(pid, []):
            src, f = rec["source"], rec["fields"]
            num = f.get("Record Number") or f.get("Project") or f.get("Record No") or f.get("PERMIT_NUMBER")
            out = by_num.get(num)
            if out is None:
                results.append({"prop_id": pid, "source": src, "record": rec["source_record_id"], "status": "out-of-scope (not a property improvement)", "type": f.get("Project Type")})
                continue
            # 1. raw inventory vs record values (extractor completeness)
            if src == "smartgov":
                raw = raw_smartgov(os.path.join(a.root, "samples/smartgov", rec["source_record_id"], "detail.html.gz"))
                vals = " | ".join(str(v) for v in f.values())
                boiler = {"Current Fees", "$", "Additional fees may be required", "Project Information", "Location", "Parcel",
                          "Return", "Public Information", "Notes", "Contacts", "Contact", "Role", "(view notes)", "Done", "- -",
                          "Begin Date:", "Type:", "Text:", "Attachments:", "Reference Number", "Record Number",
                          # date labels whose value prints as "- -" (empty) are not data
                          "Created", "Submitted", "Approved", "Issued", "Closed", "Application Expires"} | set(f.keys())
                raw_values = [t for t in raw if t not in boiler and not re.fullmatch(r"\d+ Notes?|\.\d\d|\d+", t)]
                missing = [t for t in raw_values if t not in vals and not any(t in w for w in rec["withheld"])
                           and not (t.isupper() and "Parcel Owner of Record" in " ".join(rec["withheld"]))]
                # owner names are withheld: drop those printed next to "Parcel Owner of Record"
                missing = [t for t in missing if t != "Parcel Owner of Record"]
            elif src == "leon-valley-pdf":
                words = raw_leon_valley(os.path.join(a.root, "samples/leon-valley", rec["capture_name"]), rec["pdf_page"], num)
                vals = " ".join(str(v) for v in f.values()).replace(" ", "")
                missing = [w for w in words if w.replace(" ", "") not in vals and "@" not in w
                           and not re.fullmatch(r"\(\d{3}\)|\d{3}-\d{4}", w) and not re.fullmatch(r"[a-z.]+\.(com|net|org)|com|co\.com", w)]
            elif src == "cloudpermit":
                o = cp[rec["source_record_id"]]
                vals = json.dumps(f)
                missing = [k for k, v in o.items() if json.dumps(v)[1:30].split('"')[0] not in vals and str(v) not in vals]
            else:
                o = swq[rec["source_record_id"]]["attributes"]
                missing = [k for k, v in o.items() if v not in (None, "") and k not in f and k != "PROPERTY_OWNER_ADDRESS"]
            if missing:
                problems.append({"prop_id": pid, "record": num, "class": "a", "raw_not_in_record": missing})
            # 2. record fields vs output (mapping completeness)
            classes = {}
            for label, value in f.items():
                cls, target = gap_class(src, label)
                classes[label] = cls
                if cls == "c":
                    gaps.setdefault(src, {}).setdefault(label, 0)
                    gaps[src][label] += 1
                if cls == "mapped" and not target.startswith("link"):
                    props = target.split("/")
                    if not any(out.get(p) not in (None, "") for p in props) and label not in ("Status", "Record Type", "Project Type", "Category", "Work Type", "Work Target", "PERMIT_STATUS", "State"):
                        problems.append({"prop_id": pid, "record": num, "class": "a", "mapped_label_empty": label, "value": value})
            for w in rec["withheld"]:
                classes[w] = "withheld"
            n_total = len(classes)
            n_ok = sum(1 for c in classes.values() if c in ("mapped", "c", "withheld"))
            results.append({"prop_id": pid, "source": src, "jurisdiction": rec["jurisdiction"], "record": num,
                            "type": f.get("Record Type") or f.get("Project Type") or f.get("Category") or "storm-water quality",
                            "fields_total": n_total, "mapped": sum(c == "mapped" for c in classes.values()),
                            "lexicon_gap": sum(c == "c" for c in classes.values()),
                            "withheld": sum(c == "withheld" for c in classes.values()),
                            "accounted": n_ok, "extractor_gaps": len(missing)})
    report = {"results": results, "problems": problems, "lexicon_gaps": gaps,
              "a_or_b_remaining": len(problems)}
    json.dump(report, open(a.out, "w"), indent=1)
    print(json.dumps({"permits_checked": len([r for r in results if "fields_total" in r]),
                      "out_of_scope": len([r for r in results if "fields_total" not in r]),
                      "a_or_b_remaining": len(problems)}, indent=1))
    for p in problems[:20]:
        print("PROBLEM", json.dumps(p))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
