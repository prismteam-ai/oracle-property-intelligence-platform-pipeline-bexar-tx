"""Pull maps.bexar.org Parcels/MapServer/0 (the layer the COSA AGOL point-in-parcel used): PropID, LglDesc, Roll, IS_UDI, UDIPARNT only
(no owner/mailing fields). Pages of 1000 by OBJECTID order; each page saved with a receipt line (url, params, status, sha256).
usage: bcad_parcels_pull.py <out dir>"""
import hashlib, json, os, sys, time, urllib.parse, urllib.request
OUT = sys.argv[1]; os.makedirs(f"{OUT}/pages", exist_ok=True)
URL = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
done = {json.loads(l)["page"] for l in open(f"{OUT}/receipts.jsonl")} if os.path.exists(f"{OUT}/receipts.jsonl") else set()
rc = open(f"{OUT}/receipts.jsonl", "a"); i = 0
while True:
    f = f"{OUT}/pages/{i:05d}.json"
    if i in done and os.path.exists(f):
        n = len(json.load(open(f))["features"])
    else:
        p = {"where": "1=1", "outFields": "OBJECTID,PropID,LglDesc,Roll,IS_UDI,UDIPARNT", "returnGeometry": "false",
             "orderByFields": "OBJECTID", "resultOffset": str(i * 1000), "resultRecordCount": "1000", "f": "json"}
        for a in range(8):
            try:
                with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(p), timeout=120) as r:
                    b = r.read(); st = r.status
                d = json.loads(b)
                if "features" in d: break
                raise ValueError(str(d)[:200])
            except Exception as e:
                print("retry", i, a, e, flush=True); time.sleep(5 * (a + 1))
        else:
            sys.exit(f"page {i} failed")
        open(f, "wb").write(b); n = len(d["features"])
        rc.write(json.dumps({"page": i, "url": URL, "params": p, "status": st, "rows": n, "sha256": hashlib.sha256(b).hexdigest(),
                             "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n"); rc.flush()
        time.sleep(0.3)
    if n == 0: break
    i += 1
print("pages", i)
