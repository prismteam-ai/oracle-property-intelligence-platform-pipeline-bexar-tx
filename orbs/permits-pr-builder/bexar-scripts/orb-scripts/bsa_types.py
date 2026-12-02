import csv, glob, json, os, re, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~"); R = f"{H}/bexar-in/permits3/x/stage/buildsa-raw"
pubn = set(pq.read_table(f"{H}/bexar-in/live/pi/property_improvement.parquet", columns=["permit_number"]).column(0).to_pylist())
ev = json.load(open("/tmp/type-map-evidence.json"))
NONPERMIT = re.compile(r'Application|Complaint|Investigation|Request|Inquiry|Verification|Contact Information|Board of Adjustment|Zoning|Plat|Determination|Bond|Case|Renewal|Extension|Periodic|Tag', re.I)
seen = set(); c = collections.Counter(); st = collections.Counter(); stat = collections.defaultdict(collections.Counter)
for f in sorted(glob.glob(f"{R}/*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")):
        n = (r.get("Record Number") or "").strip()
        if not n or n in seen: continue
        seen.add(n)
        t = r.get("Record Type") or ""
        if "TMP" in n: st["tmp"] += 1; continue
        if NONPERMIT.search(t): st["app"] += 1; continue
        if re.match(r'^\d+-\d+$', n): st["hansen"] += 1; continue
        if n in pubn: st["pub"] += 1; continue
        c[t] += 1; stat[t][r["Status"]] += 1; st["cand"] += 1
print(dict(st))
for t, k in c.most_common(): print(f"{k:6d}  {t!r}  ev={ev.get(t, [[None,0]])[0]}  {dict(stat[t].most_common(3))}")
