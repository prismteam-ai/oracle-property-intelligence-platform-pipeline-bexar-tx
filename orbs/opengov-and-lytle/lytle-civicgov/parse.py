"""Parse harvested Lytle CivicGov pages into permits.csv (all) and the list rows into list.csv.

Usage: python3 -I parse.py <data_dir>
"""
import csv, html, json, os, re, sys

D = sys.argv[1]
BASE = "https://www.civicgov4.com/tx_lytle/portal/index.php"
receipts = {}
for line in open(os.path.join(D, "receipts.jsonl")):
    r = json.loads(line)
    if r["status"] == 200:
        receipts[r["file"]] = r

FIELDS = ["Permit #", "Application #", "Status", "Parcel #", "Location", "Unit", "City", "State", "Zip",
          "Building", "Permit Type", "File Date", "Issued Date", "Expiration Date", "Renew Date",
          "Contractor Business Name"]

rows = []
for fn in sorted(os.listdir(os.path.join(D, "raw", "view"))):
    s = open(os.path.join(D, "raw", "view", fn), encoding="utf-8").read()
    rec = {"civicgov_id": int(fn.split(".")[0])}
    for label, val in re.findall(r"<b>\s*([^<:]+?)\s*:\s*</b>(.*?)</div>", s, flags=re.S):
        val = html.unescape(re.sub(r"<[^>]+>", " ", val))
        rec[label.strip()] = re.sub(r"\s+", " ", val).strip()
    rel = os.path.join("raw", "view", fn)
    rc = receipts.get(rel, {})
    rec["source_url"] = f"{BASE}?r=permits/view&id={rec['civicgov_id']}"
    rec["fetched_at"] = rc.get("fetched_at")
    rec["sha256"] = rc.get("sha256")
    rec["raw_file"] = rel
    rows.append(rec)

extra = sorted({k for r in rows for k in r} - set(FIELDS) - {"civicgov_id", "source_url", "fetched_at", "sha256", "raw_file"})
cols = ["civicgov_id"] + FIELDS + extra + ["source_url", "fetched_at", "sha256", "raw_file"]
with open(os.path.join(D, "permits_all.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, cols)
    w.writeheader()
    w.writerows(rows)
print("parsed", len(rows), "extra labels", extra)
