"""Spot check: BCAD live HGO property-detail-data (Year 2026) for 10 random PropIDs of the 48 #249 new properties on the
'absent from map layer' list, plus control 1000001. One worker, 5 s apart. Writes ~/bexar-in/next/hgo_spot48.jsonl (status, sha256,
legal/inactive fields only; no owner names printed).  usage: hgo_spot48.py"""
import hashlib, json, os, random, time, urllib.request
H = os.path.expanduser("~")
ids = json.load(open(f"{H}/bexar-in/next/p7_retired_overlap.json"))["new_in_retired"]
pick = ["1000001"] + sorted(random.Random(249).sample(ids, 10), key=int)
URL = "https://hgo.harrisgovern.com/bexar/api/property/property-details/property-detail-data?PropertyId={}&Year=2026"
out = open(f"{H}/bexar-in/next/hgo_spot48.jsonl", "w")
for p in pick:
    try:
        r = urllib.request.urlopen(urllib.request.Request(URL.format(p), headers={"accept": "application/json", "user-agent": "Mozilla/5.0"}), timeout=60)
        st, b = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, b = e.code, e.read()
    d = {}
    try: d = json.loads(b) if b else {}
    except ValueError: pass
    flat = json.dumps(d).upper()
    keys = {k: v for k, v in (d.items() if isinstance(d, dict) else []) if any(w in k.lower() for w in ("legal", "status", "inactive", "deleted", "propertyid", "propid", "situs", "year"))}
    rec = {"pid": p, "http": st, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "fields": {k: str(v)[:120] for k, v in keys.items()},
           "top_keys": list(d)[:25] if isinstance(d, dict) else type(d).__name__,
           "mentions_retired": any(w in flat for w in ("MERGE", "DELETED", "INACTIVE"))}
    out.write(json.dumps(rec) + "\n"); out.flush()
    print(p, st, len(b), rec["mentions_retired"], json.dumps(rec["fields"])[:300])
    time.sleep(5)
