import csv, glob, os, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~"); R = f"{H}/bexar-in/permits3/x/stage/buildsa-raw"
t = pq.read_table(f"{H}/bexar-in/live/pi/property_improvement.parquet", columns=["permit_number","application_received_date","permit_issue_date"]).to_pylist()
cnt = collections.Counter(r["permit_number"] for r in t); pub = {r["permit_number"]: r for r in t if cnt[r["permit_number"]] == 1}
c = collections.Counter()
for f in glob.glob(f"{R}/*.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")):
        n = r["Record Number"].strip(); p = pub.get(n)
        if not p: continue
        mm, dy, y = r["Date"].split("/"); iso = f"{y}-{mm}-{dy}"
        if iso in (p["permit_issue_date"], p["application_received_date"]): continue
        c[(r["Status"], "before_app" if iso < (p["application_received_date"] or "9") else ("before_issue" if iso < (p["permit_issue_date"] or "9") else "after_issue"))] += 1
print(c.most_common(12))
