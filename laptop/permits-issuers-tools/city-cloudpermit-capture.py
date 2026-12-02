# Capture Cloudpermit public-records search pages (plain JSON POST) with a receipt per file. Resumable (skips complete pages).
#   python3 -I city-cloudpermit-capture.py <out-dir> <domain-group-id> <permit-type,...> [limit=50]
import sys, os, json, hashlib, time, urllib.request, datetime
out, dg, pts = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
limit = int(sys.argv[4]) if len(sys.argv) > 4 else 50
URL = "https://us.cloudpermit.com/api/command/public-records/search-applications"
os.makedirs(out, exist_ok=True)
tag = "-".join(p.split("/")[-1] for p in pts)
skip, total = 0, None
while total is None or skip < total:
    fn = os.path.join(out, f"search-{tag}-skip{skip:05d}.json")
    body = {"domain-group-id": dg, "permit-types": pts, "skip": skip, "limit": limit, "sort-condition": ["created", "asc"]}
    if os.path.exists(fn + ".receipt.json"):
        total = json.load(open(fn))["total-count"]; skip += limit; continue
    t = time.time()
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"content-type": "application/json", "accept": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        status, raw = r.status, r.read()
    d = json.loads(raw); total = d["total-count"]
    open(fn, "wb").write(raw)
    rec = {"source_http_request": {"method": "POST", "url": URL, "headers": {"content-type": "application/json"}, "json": body},
           "http_status": status, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "records": len(d["results"]),
           "total_count": total, "elapsed_s": round(time.time() - t, 3),
           "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    json.dump(rec, open(fn + ".receipt.json", "w"), indent=1)
    print(fn, status, rec["records"], total, rec["elapsed_s"])
    skip += limit
