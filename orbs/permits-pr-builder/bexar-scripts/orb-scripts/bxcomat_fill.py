"""Fill missing BxCoMAT pages top-down with N threads (same params/receipts as bxcomat_pull.py); backs off on any error.
usage: bxcomat_fill.py <out-dir> <threads>"""
import concurrent.futures as cf, hashlib, json, os, sys, threading, time, urllib.parse, urllib.request
OUT, T = sys.argv[1], int(sys.argv[2]); URL = "https://maps.bexar.org/arcgis/rest/services/PW/BxCoOpenGov/MapServer/0/query"
FIELDS = "OBJECTID,PropID,HOUSE_NUMB,PreDir,Street_Nam,Street_Typ,PostDir,Situs_unit,ZIPCode,Address,City"
lock = threading.Lock(); errs = [0]
def one(a):
    p = f"{OUT}/pages/{a}.json"
    if os.path.exists(p): return 0
    params = {"where": f"OBJECTID>={a} AND OBJECTID<{a + 1000}", "outFields": FIELDS, "returnGeometry": "false", "orderByFields": "OBJECTID", "f": "json"}
    for k in range(6):
        try:
            b = urllib.request.urlopen(urllib.request.Request(URL + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "bexar-permits-linker/1.0 (Elephant Atlas)"}), timeout=90).read()
            d = json.loads(b)
            if "error" in d or d.get("exceededTransferLimit"): raise RuntimeError(str(d.get("error")))
            break
        except Exception as e:
            with lock: errs[0] += 1
            time.sleep(10 * (k + 1))
    else: raise SystemExit(f"failed {a}")
    if os.path.exists(p): return 0
    with lock:
        open(p, "wb").write(b)
        open(f"{OUT}/receipts.jsonl", "a").write(json.dumps({"url": URL, "params": params, "status": 200, "sha256": hashlib.sha256(b).hexdigest(),
            "rows": len(d["features"]), "file": os.path.basename(p), "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
    time.sleep(0.3); return 1
with cf.ThreadPoolExecutor(T) as ex: n = sum(ex.map(one, range(728001, 0, -1000)))
print("filled", n, "errors", errs[0])
