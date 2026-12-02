"""Full-capture record extraction for the Bexar city-permits track.

The vendored extract/extract_records.py reads the *sample* layout (samples/cloudpermit/
search-applications.json, samples/swq/swq-all.json, leon-valley/<rid>.pdf + seed CSV). The full
capture (capture/full_capture.py) writes a different layout, so only the per-source iterators are
re-implemented here; every parser (parse_smartgov, parse_leon_valley, the Cloudpermit field
mapping, the SWQ attribute handling, LV_PII withholding) is the vendored code, imported unchanged.

Completed items only:
  smartgov/details/<guid>/          receipt.json "ready": true and sha256(page) == receipt sha256
  leon-valley/<name>.pdf            <name>.receipt.json http_status 200 and sha256 matches
  cloudpermit/search-applications-skip<NNNNN>.json   receipt 200 and sha256 matches
  swq/swq-<offset>.json             receipt 200 and sha256 matches
A file without a matching receipt (still being written, or rewritten by a retry round) is skipped
and counted, never read as data.
"""
import glob
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "vendor", "oracle-bexar", "city-permits", "extract"))
import extract_records as X  # noqa: E402  (vendored, unchanged)


def _receipt_ok(data_path, receipt_path, need_200=True):
    try:
        rec = json.load(open(receipt_path))
    except (OSError, ValueError):
        return None
    if need_200 and rec.get("http_status") != 200:
        return None
    try:
        if X.sha256_file(data_path) != rec.get("sha256"):
            return None
    except OSError:
        return None
    return rec


def smartgov_records(root, stats, errors):
    for d in sorted(glob.glob(os.path.join(root, "smartgov", "details", "*"))):
        rid = os.path.basename(d)
        try:
            receipt = json.load(open(os.path.join(d, "receipt.json")))
        except (OSError, ValueError):
            stats["smartgov_not_ready"] += 1
            continue
        if receipt.get("ready") is not True:
            stats["smartgov_not_ready"] += 1
            continue
        try:
            page = gzip.open(os.path.join(d, "detail.html.gz")).read().decode("utf-8")
        except (OSError, EOFError, UnicodeDecodeError):
            stats["smartgov_unreadable"] += 1
            continue
        if hashlib.sha256(page.encode()).hexdigest() != receipt["sha256"]:
            stats["smartgov_digest_mismatch"] += 1
            continue
        try:
            fields, withheld = X.parse_smartgov(page)
        except ValueError as e:
            errors.append({"source": "smartgov", "item": rid, "error": str(e)[:300]})
            continue
        if "Record Number" not in fields or "Location Line 1" not in fields:
            errors.append({"source": "smartgov", "item": rid, "error": "readiness condition failed (Record Number + Location)"})
            continue
        stats["smartgov_details_used"] += 1
        parcel = fields.get("Parcel")
        keys = {"situs": fields.get("Location Line 1"), "situs_city_line": fields.get("Location Line 2")}
        if parcel and X.re.fullmatch(r"\d{5}-\d{3}-\d{4}", parcel):
            keys["geo_id"] = parcel
        elif parcel and X.re.fullmatch(r"\d+", parcel):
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


def leon_valley_records(root, stats, errors):
    d = os.path.join(root, "leon-valley")
    for path in sorted(glob.glob(os.path.join(d, "*.pdf"))):
        name = os.path.basename(path)
        receipt = _receipt_ok(path, path[:-4] + ".receipt.json")
        if not receipt:
            stats["leon_valley_pdf_not_complete"] += 1
            continue
        try:
            rows, meta = X.parse_leon_valley(path)
        except Exception as e:  # one unparseable report must not stop the track
            errors.append({"source": "leon-valley-pdf", "item": name, "error": f"{type(e).__name__}: {str(e)[:300]}"})
            continue
        stats["leon_valley_pdfs_used"] += 1
        url = receipt["source_http_request"]["url"]
        for r in rows:
            withheld = [k for k in X.LV_PII if k in r]
            fields = {k: v for k, v in r.items() if k not in X.LV_PII and not k.startswith("_") and v}
            fields["Report Generated"] = meta["generated"]
            if meta["period"]:
                fields["Report Period"] = " to ".join(meta["period"])
            yield {
                "source": "leon-valley-pdf",
                "jurisdiction": "leon-valley",
                "source_record_id": fields["Project"],
                "source_http_request": {"method": "GET", "url": url},
                "capture_sha256": receipt["sha256"],
                "capture_name": name,
                "layout": meta["layout"],
                "pdf_page": r["_page"],
                "fields": fields,
                "withheld": sorted(withheld),
                "link_keys": {"situs": fields.get("Address")},
            }


def cloudpermit_records(root, stats, errors):
    seen = set()
    total = None
    for path in sorted(glob.glob(os.path.join(root, "cloudpermit", "search-applications-skip*.json"))):
        if path.endswith(".receipt.json"):
            continue
        receipt = _receipt_ok(path, path[:-5] + ".receipt.json")
        if not receipt:
            stats["cloudpermit_page_not_complete"] += 1
            continue
        data = json.load(open(path))
        total = data.get("total-count")
        stats["cloudpermit_pages_used"] += 1
        for rec in _cloudpermit_page(data, receipt):
            if rec["source_record_id"] in seen:
                stats["cloudpermit_duplicate_across_pages"] += 1
                continue
            seen.add(rec["source_record_id"])
            yield rec
    stats["cloudpermit_total_count"] = total or 0
    if total is not None and len(seen) != total:
        errors.append({"source": "cloudpermit", "item": "pages", "error": f"{len(seen)} records != total-count {total} (capture incomplete)"})


def _cloudpermit_page(data, receipt):
    """Vendored cloudpermit_records() body for one page (field mapping unchanged)."""
    digest = receipt["sha256"]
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
        for k, v in r.items():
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


def swq_records(root, stats, errors):
    for path in sorted(glob.glob(os.path.join(root, "swq", "swq-*.json"))):
        if path.endswith(".receipt.json"):
            continue
        receipt = _receipt_ok(path, path[:-5] + ".receipt.json")
        if not receipt:
            stats["swq_page_not_complete"] += 1
            continue
        stats["swq_pages_used"] += 1
        data = json.load(open(path))
        for f in data["features"]:  # vendored swq_records() body, unchanged
            a = f["attributes"]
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
                "capture_sha256": receipt["sha256"],
                "fields": fields,
                "withheld": withheld,
                "link_keys": {"point": [g["x"], g["y"]]} if "x" in g else {},
            }


def extract(root, out_path, stats, errors):
    n = {}
    with open(out_path, "w") as out:
        for g in (smartgov_records(root, stats, errors), leon_valley_records(root, stats, errors),
                  cloudpermit_records(root, stats, errors), swq_records(root, stats, errors)):
            for r in g:
                out.write(json.dumps(r, sort_keys=True) + "\n")
                n[r["source"]] = n.get(r["source"], 0) + 1
    return n
