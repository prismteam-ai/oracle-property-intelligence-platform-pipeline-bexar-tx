"""Page through a public ArcGIS FeatureServer layer by OBJECTID ranges of 1000; write features as JSON
lines and one receipt line per request (method, url, params, status, bytes, sha256, time).
Usage: fetch_arcgis.py <layer_url> <out.jsonl> <receipts.jsonl> [outFields] [returnGeometry] [extra k=v,...]
Resumable (ranges whose ids are all present are skipped by count). Stops at once on 401/403/429 or a
non-JSON answer (no logins, no bypass)."""
import hashlib, json, sys, time, urllib.parse, urllib.request

layer, out, rec = sys.argv[1:4]
fields = sys.argv[4] if len(sys.argv) > 4 else "*"
geom = sys.argv[5] if len(sys.argv) > 5 else "false"
extra = dict(kv.split("=", 1) for kv in sys.argv[6].split(",")) if len(sys.argv) > 6 and sys.argv[6] else {}
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


def get(params):
    url = f"{layer}/query?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        t = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                body, st = r.read(), r.status
        except urllib.error.HTTPError as e:
            body, st = e.read(), e.code
        except Exception:
            time.sleep(5 * (attempt + 1)); continue
        with open(rec, "a") as f:
            f.write(json.dumps({"method": "GET", "url": f"{layer}/query", "params": params, "status": st, "bytes": len(body),
                                "sha256": hashlib.sha256(body).hexdigest(), "at": round(t, 1)}) + "\n")
        if st in (401, 403, 429):
            sys.exit(f"refused {st}")
        try:
            d = json.loads(body)
        except ValueError:
            sys.exit("non-JSON answer")
        if "error" in d:
            time.sleep(5 * (attempt + 1)); continue
        return d
    sys.exit("gave up")


stat = '[{"statisticType":"max","onStatisticField":"OBJECTID","outStatisticFieldName":"m"}]'
mx = get({"where": "1=1", "outStatistics": stat, "f": "json"})["features"][0]["attributes"]["m"]
have = {}
try:
    for l in open(out):
        i = json.loads(l)["attributes"]["OBJECTID"]
        have.setdefault(i // 1000, set()).add(i)
except FileNotFoundError:
    pass
print(f"max OBJECTID {mx}", flush=True)
n = 0
with open(out, "a") as fh:
    for b in range(0, mx // 1000 + 1):
        lo, hi = b * 1000, b * 1000 + 999
        w = f"OBJECTID>={lo} AND OBJECTID<={hi}"
        got = have.get(b, set())
        if got:
            c = get({"where": w, "returnCountOnly": "true", "f": "json"})["count"]
            if c == len(got):
                continue
        d = get({"where": w, "outFields": fields, "returnGeometry": geom, "resultRecordCount": 2000, "f": "json", **extra})
        for ft in d["features"]:
            if ft["attributes"]["OBJECTID"] not in got:
                fh.write(json.dumps(ft) + "\n"); n += 1
        if b % 50 == 0:
            print(f"range {b}/{mx // 1000}, new {n}", flush=True)
print("done, new", n, flush=True)
