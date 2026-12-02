"""Pull BxCoMAT (maps.bexar.org PW/BxCoOpenGov/MapServer/0) address fields only (no owner fields, no geometry), paged by
OBJECTID ranges of 1000. Resumable. Writes <out>/pages/<lo>.json and receipts.jsonl (url, params, status, sha256, rows).
usage: bxcomat_pull.py <out-dir>"""
import hashlib, json, os, sys, time, urllib.parse, urllib.request
OUT = sys.argv[1]; os.makedirs(f"{OUT}/pages", exist_ok=True)
URL = "https://maps.bexar.org/arcgis/rest/services/PW/BxCoOpenGov/MapServer/0/query"
FIELDS = "OBJECTID,PropID,HOUSE_NUMB,PreDir,Street_Nam,Street_Typ,PostDir,Situs_unit,ZIPCode,Address,City"
def get(params):
    for a in range(6):
        try:
            b = urllib.request.urlopen(urllib.request.Request(URL + "?" + urllib.parse.urlencode(params),
                                       headers={"User-Agent": "bexar-permits-linker/1.0 (Elephant Atlas)"}), timeout=90).read()
            d = json.loads(b)
            if "error" in d: raise RuntimeError(d["error"])
            return b, d
        except Exception as e:
            print("retry", params.get("where"), e, flush=True); time.sleep(5 * (a + 1))
    raise SystemExit("failed " + str(params))
_, st = get({"where": "1=1", "outStatistics": json.dumps([{"statisticType": "min", "onStatisticField": "OBJECTID", "outStatisticFieldName": "lo"},
                                                         {"statisticType": "max", "onStatisticField": "OBJECTID", "outStatisticFieldName": "hi"}]), "f": "json"})
lo, hi = st["features"][0]["attributes"]["lo"], st["features"][0]["attributes"]["hi"]
print("oid range", lo, hi, flush=True)
rc = open(f"{OUT}/receipts.jsonl", "a"); total = 0
for a in range(lo, hi + 1, 1000):
    p = f"{OUT}/pages/{a}.json"
    if os.path.exists(p): total += len(json.load(open(p))["features"]); continue
    params = {"where": f"OBJECTID>={a} AND OBJECTID<{a + 1000}", "outFields": FIELDS, "returnGeometry": "false", "orderByFields": "OBJECTID", "f": "json"}
    b, d = get(params)
    if d.get("exceededTransferLimit"): raise SystemExit(f"page {a} exceeded limit")
    open(p, "wb").write(b); total += len(d["features"])
    rc.write(json.dumps({"url": URL, "params": params, "status": 200, "sha256": hashlib.sha256(b).hexdigest(), "rows": len(d["features"]),
                         "file": os.path.basename(p), "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n"); rc.flush()
    time.sleep(0.3)
print("done rows", total, flush=True); open(f"{OUT}/DONE", "w").write(str(total))
