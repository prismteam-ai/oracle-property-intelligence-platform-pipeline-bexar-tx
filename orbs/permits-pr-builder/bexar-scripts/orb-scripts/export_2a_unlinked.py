"""BuildSA 2a unlinked rows -> jsonl.gz for the SA matching rules. Joins the build's unlinked.jsonl to the
exact export row (first window in (module, start, end) order, as the build) and its window receipt."""
import csv, gzip, json, os, re, sys
H = os.path.expanduser("~"); W = f"{H}/bexar-data/converted4/_work/buildsa-2a"; R = f"{H}/bexar-in/permits3b/x/raw"; out = sys.argv[1]
unl = {}
for l in open(f"{W}/unlinked.jsonl"):
    r = json.loads(l); unl[r["permit_number"]] = r
WIN = re.compile(r"^([A-Za-z]+)_(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.csv$")
seen, n = set(), 0
with gzip.open(out, "wt") as f:
    for name in sorted(x for x in os.listdir(R) if WIN.match(x)):
        rec = json.load(open(f"{R}/{name}.receipt.json"))
        for i, row in enumerate(csv.DictReader(open(f"{R}/{name}", encoding="utf-8-sig", newline="")), start=2):
            num = row["Record Number"].strip()
            if num in seen: continue
            seen.add(num)
            u = unl.get(num)
            if not u: continue
            mm, dd, yy = (row["Date"].split("/") + ["", "", ""])[:3]
            f.write(json.dumps({
                "permit_number": num, "record_type": row["Record Type"].strip(), "status": row["Status"].strip(),
                "date": f"{yy}-{mm}-{dd}" if yy else None, "address": row["Address"],
                "street_key": u.get("key"), "zip": u.get("zip") or None, "unlink_reason": u["reason"],
                "candidates": u.get("candidates", []), "project_name": row["Project Name"], "description": row["Description"],
                "created_by": row["Created By"], "source": {"file": name, "csv_row": i, "sha256": rec["sha256"], "request": rec["request"]},
            }) + "\n")
            n += 1
print(n, "rows of", len(unl))
