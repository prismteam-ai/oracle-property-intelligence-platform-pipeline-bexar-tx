import sys, json, hashlib, time, urllib.request, urllib.parse, os
base, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
rec = open(os.path.join(out, "receipts.jsonl"), "a")
def get(url):
    t = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    req = urllib.request.Request(url, headers={"User-Agent": "bexar-permit-research/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        code, b = r.status, r.read()
    rec.write(json.dumps({"url": url, "http": code, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "time": t}) + "\n"); rec.flush()
    if code != 200: sys.exit(f"HTTP {code}")
    return b
meta = get(base + "?f=json"); open(os.path.join(out, "layer.json"), "wb").write(meta)
m = json.loads(meta); page = min(m.get("maxRecordCount", 1000), 2000); time.sleep(1)
cnt = json.loads(get(base + "/query?where=1%3D1&returnCountOnly=true&f=json"))["count"]
n, off = 0, 0
with open(os.path.join(out, "rows.jsonl"), "w") as f:
    while True:
        time.sleep(1)
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": "2278",
             "orderByFields": m.get("objectIdField") or "FID", "resultOffset": off, "resultRecordCount": page, "f": "json"})
        d = json.loads(get(base + "/query?" + q))
        if "error" in d: sys.exit(str(d["error"]))
        feats = d.get("features", [])
        for ft in feats: f.write(json.dumps(ft, separators=(",", ":")) + "\n")
        n += len(feats); off += len(feats)
        if not feats or (not d.get("exceededTransferLimit") and len(feats) < page): break
print("count", cnt, "captured", n, "match", cnt == n)
