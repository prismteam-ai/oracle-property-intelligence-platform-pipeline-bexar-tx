import csv, glob, json, os, re, collections
import pyarrow.parquet as pq
H = os.path.expanduser("~"); R = f"{H}/bexar-in/permits3/x/stage/buildsa-raw"
t = pq.read_table(f"{H}/bexar-in/live/pi/property_improvement.parquet").to_pylist()
cnt = collections.Counter(r["permit_number"] for r in t)
pub = {r["permit_number"]: r for r in t if cnt[r["permit_number"]] == 1}
seen = set(); dd = collections.Counter(); ts = collections.defaultdict(collections.Counter); stt = collections.defaultdict(collections.Counter)
for f in sorted(glob.glob(f"{R}/*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")):
        n = (r.get("Record Number") or "").strip()
        if not n or n in seen or n not in pub: continue
        seen.add(n); p = pub[n]
        mm, dy, y = r["Date"].split("/"); iso = f"{y}-{mm}-{dy}"
        k = ("issue" if iso == p["permit_issue_date"] else "") + ("+app" if iso == p["application_received_date"] else "")
        dd[k or "neither"] += 1; stt[r["Status"]][k or "neither"] += 1
        ts[r["Record Type"]][(p["improvement_type"], p["improvement_action"])] += 1
print(dict(dd)); [print(" ", s, dict(c)) for s, c in sorted(stt.items(), key=lambda x: -sum(x[1].values()))[:12]]
json.dump({k: [[list(a), n] for a, n in v.most_common()] for k, v in ts.items()}, open("/tmp/type-map-evidence.json", "w"), indent=0)
print(len(ts)); [print(" ", k, v.most_common(3)) for k, v in sorted(ts.items(), key=lambda x: -sum(x[1].values()))[:60] if len(v) > 1]
