"""Stage China Grove Aug 2026 permits (page 6 image table of the 2026-10-01 Staff & Mayor Reports PDF,
read with tesseract --psm 4 at 300 dpi and checked visually) -> staged/china_grove_aug2026_permits.jsonl."""
import json, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from linker import Index
ix = Index(["78263", "78222", "78220", "78223"])
url = "https://05ec3330-f478-43a0-b219-f04eae2f808d.filesusr.com/ugd/80f3e6_0a9cf9bd0885461193bffe042fd3391b.pdf"
rows = [("7411 US HWY 87", "PROSPERITY BANK", "COO"), ("7428 REAL RD", "BAIRD FOUNDATION REPAIR", "FOUNDATION REPAIR"),
        ("7424 REAL RD", "WILL FIX IT", "ELECTRIC"), ("7424 REAL RD", "WILL FIX IT", "PLUMBING"),
        ("7630 TRIPLE BEND", "RKK CUSTOM HOMES - RYAN B.", "GARAGE"), ("7210 TIERRA BONITA", "HOMEOWNER", "DRIVEWAY"),
        ("7021 TIERRA BONITA", "HOMEOWNER/SAFEGUARD", "ACCESSORY BUILDING"), ("7322 TRIPLE ELM", "HOMEOWNER", "FENCE")]
out = []
for a, n, d in rows:
    pid, how, key = ix.link(a)
    if pid:
        out.append(dict(source="china_grove_staff_mayor_reports",
                        request_identifier=f"CG-2026-08-{a.replace(' ', '_')}-{d.replace(' ', '_')}",
                        source_http_request={"method": "GET", "url": url},
                        source_document={"url": url, "page": 6, "meeting": "2026-10-01 city council regular meeting",
                                         "table": "August 2026 Permits (image; OCR + visual check)"},
                        permit_number=None, permit_type=d, permit_month="2026-08", applicant_name=n,
                        address_as_printed=a, address_key=key, bcad_property_id=pid,
                        link_method="unique_exact_normalized_address_in_city_zips", situs_address=ix.addr.get(pid),
                        first_permit_property=pid not in ix.permitted))
os.makedirs("staged", exist_ok=True)
open("staged/china_grove_aug2026_permits.jsonl", "w").write("".join(json.dumps(o) + "\n" for o in out))
print(len(out))
