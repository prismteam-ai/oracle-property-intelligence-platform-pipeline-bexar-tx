"""Parse harvested search pages into permits CSVs.

Writes OUT/all-permits.csv (every row) and OUT/building-permits.csv (building permits only).
Issued date is the IssuedOn day the row was returned for.
"""
import csv, html, json, re, sys
from collections import Counter

OUT = sys.argv[1]
HOST = "https://ci-converse-tx.smartgovcommunity.com"

# Construction and trade permits on a property.
KEEP = {
    "Residential New Building", "Residential Addition/Alteration/Repair", "Residential Deck/Patio/Carport/Shed",
    "Residential Electrical", "Residential Flatwork", "Residential Foundation Repair", "Residential Mechanical/HVAC",
    "Residential Plumbing", "Commercial New Building", "Commercial Addition/Alteration/Repair", "Commercial Electrical",
    "Commercial Flatwork", "Commercial Foundation Repair", "Commercial Mechanical/HVAC", "Commercial Plumbing",
    "Re-Roof", "Solar", "Swimming Pool", "Fence", "Demolition", "Gas", "Irrigation", "Site Development",
    "New Fire Alarm System", "Fire Alarm Modification", "New Sprinkler System", "Sprinkler  Modification with Heads",
    "Sprinkler Modification without Heads", "Vent/Hood Suppression System", "Alternative Fire Protection System",
    "Private Fire Hydrant /Fire Line", "PST (Tanks)  Install/Removal", "Building Permit Template",
}
KEEP = {re.sub(r"\s+", " ", t) for t in KEEP}  # rows are whitespace-collapsed by text()

def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()

receipts = {json.loads(l)["file"]: json.loads(l) for l in open(OUT + "/receipts.jsonl")}
rows, seen = [], {}
for file, rec in sorted(receipts.items()):
    if not re.match(r"raw/\d{4}-\d\d-\d\d-p\d+\.html$", file):
        continue
    issued = file[4:14]
    page = open(f"{OUT}/{file}", encoding="utf-8").read()
    for item in page.split('class="search-result-item"')[1:]:
        item = item.split("</article>")[0]
        guid = re.search(r"Detail/([0-9a-f-]{36})", item).group(1)
        number = text(re.search(r"(?s)search-result-title.*?<a[^>]*>(.*?)</a>", item).group(1))
        cols = re.findall(r'(?s)<div class="col-lg-3">(.*?)</div>\s*(?=<div class="col-lg-3">|</div>\s*</div>)', item)
        divs = [text(d) for d in re.findall(r"(?s)<div[^>]*>(.*?)</div>", item.split("search-result-title")[1])]
        divs = [d for d in divs if d and d != number]
        app_type, status_line = divs[0], divs[1]
        status, _, status_date = status_line.rpartition(", ")
        addr = divs[2] if len(divs) > 2 else ""
        city = divs[3] if len(divs) > 3 else ""
        row = {"permit_number": number, "record_guid": guid, "app_type": app_type, "status": status,
               "status_date": status_date, "issued": issued, "site_address": addr, "city_line": city,
               "detail_url": f"{HOST}/PermittingPublic/PermitLandingPagePublic/Index/{guid}?_conv=1",
               "keep": app_type in KEEP, "source_file": file, "source_sha256": rec["sha256"],
               "source_url": rec["url"], "source_params": json.dumps({k: v for k, v in rec["params"].items() if k != "__submitFormValidator__"}),
               "captured_at": rec["captured_at"]}
        if guid in seen:
            continue
        seen[guid] = row
        rows.append(row)

fields = list(rows[0])
for name, subset in (("all-permits.csv", rows), ("building-permits.csv", [r for r in rows if r["keep"]])):
    with open(f"{OUT}/{name}", "w", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(subset)

kept = [r for r in rows if r["keep"]]
summary = {
    "rows_all": len(rows), "rows_building": len(kept),
    "issued_min": min(r["issued"] for r in kept), "issued_max": max(r["issued"] for r in kept),
    "distinct_addresses_building": len({r["site_address"].upper() for r in kept}),
    "kept_by_type": Counter(r["app_type"] for r in kept).most_common(),
    "dropped_by_type": Counter(r["app_type"] for r in rows if not r["keep"]).most_common(),
    "status_building": Counter(r["status"] for r in kept).most_common(),
}
json.dump(summary, open(OUT + "/summary.json", "w"), indent=1)
print(json.dumps(summary, indent=1))
