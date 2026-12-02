"""COSA AGOL Permits_Issued (CoSAGIS_Opendata) pull: permit fields + X/Y only (no contact names), OBJECTID ranges of 2000.
usage: cosa_agol_pull.py <out-dir>"""
import hashlib, json, os, sys, time, urllib.parse, urllib.request
OUT = sys.argv[1]; os.makedirs(f"{OUT}/pages", exist_ok=True)
URL = "https://services.arcgis.com/g1fRTDLeMgspWrYp/arcgis/rest/services/Permits_Issued/FeatureServer/0/query"
FIELDS = "OBJECTID,Permit_Type,Permit_Number,Work_Type,Address,Date_Issued,X_COORD,Y_COORD"
def get(p):
    for a in range(6):
        try:
            b = urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(p), timeout=90).read(); d = json.loads(b)
            if "error" in d: raise RuntimeError(d["error"])
            return b, d
        except Exception as e: print("retry", e, flush=True); time.sleep(5 * (a + 1))
    raise SystemExit("failed")
_, st = get({"where": "1=1", "outStatistics": json.dumps([{"statisticType": "max", "onStatisticField": "OBJECTID", "outStatisticFieldName": "hi"}]), "f": "json"})
hi = st["features"][0]["attributes"]["hi"]; rc = open(f"{OUT}/receipts.jsonl", "a"); n = 0
for a in range(1, hi + 1, 2000):
    p = f"{OUT}/pages/{a}.json"
    if os.path.exists(p): n += len(json.load(open(p))["features"]); continue
    params = {"where": f"OBJECTID>={a} AND OBJECTID<{a + 2000}", "outFields": FIELDS, "returnGeometry": "false", "f": "json"}
    b, d = get(params)
    if d.get("exceededTransferLimit"): raise SystemExit(f"limit at {a}")
    open(p, "wb").write(b); n += len(d["features"])
    rc.write(json.dumps({"url": URL, "params": params, "status": 200, "sha256": hashlib.sha256(b).hexdigest(), "rows": len(d["features"]),
                         "file": os.path.basename(p), "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n"); rc.flush()
    time.sleep(0.3)
print("done", n, flush=True); open(f"{OUT}/DONE", "w").write(str(n))
