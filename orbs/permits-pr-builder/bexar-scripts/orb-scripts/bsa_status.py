import csv, glob, os, re, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~"); R = f"{H}/bexar-in/permits3/x/stage/buildsa-raw"
t = pq.read_table(f"{H}/bexar-in/live/pi/property_improvement.parquet", columns=["permit_number","permit_issue_date","application_received_date"]).to_pylist()
cnt = collections.Counter(r["permit_number"] for r in t); pub = {r["permit_number"]: r for r in t}
NONPERMIT = re.compile(r'Application|Complaint|Investigation|Request|Inquiry|Verification|Contact Information|Board of Adjustment|Zoning|Plat|Determination|Bond|Case|Renewal|Extension|Periodic|Tag', re.I)
seen=set(); ps=collections.Counter(); cs=collections.Counter(); m=collections.defaultdict(collections.Counter)
for f in sorted(glob.glob(f"{R}/*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")):
        n=r["Record Number"].strip()
        if not n or n in seen: continue
        seen.add(n); t_=r["Record Type"]
        if "TMP" in n or NONPERMIT.search(t_) or re.match(r'^\d+-\d+$', n): continue
        s=r["Status"]
        if n in pub:
            ps[s]+=1
            p=pub[n]; mm,dy,y=r["Date"].split("/"); iso=f"{y}-{mm}-{dy}"
            if cnt[n]==1: m[s]["issue" if iso==p["permit_issue_date"] else ("app" if iso==p["application_received_date"] else "other")]+=1
        else: cs[s]+=1
print("status | published | candidates | published Date==issue/app/other")
for s in sorted(set(ps)|set(cs), key=lambda s:-(ps[s]+cs[s])): print(f"{s!r:28} {ps[s]:7} {cs[s]:7}  {dict(m[s])}")
