"""Point-in-parcel against maps.bexar.org Parcels/MapServer/0 (PropID, Situs only), one query per distinct AGOL point.
Cache with receipts: <cache.jsonl>, one line per point. Seeds from the builder's pip_partial.jsonl receipts.
usage: pip_points.py <agol-pages-dir> <permit-list.txt> <cache.jsonl> [seed pip_partial.jsonl]"""
import glob, hashlib, json, os, sys, time, urllib.parse, urllib.request, datetime
PG, LIST, CACHE = sys.argv[1:4]; SEED = sys.argv[4] if len(sys.argv) > 4 else None
URL = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
want = set(open(LIST).read().split())
pts = set()
for f in glob.glob(f"{PG}/*.json"):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]
        if (a["Permit_Number"] or "").strip() in want and a["X_COORD"] and a["Y_COORD"]: pts.add((a["X_COORD"], a["Y_COORD"]))
done = {}
if os.path.exists(CACHE):
    for l in open(CACHE): r = json.loads(l); done[(r["x"], r["y"])] = r
o = open(CACHE, "a")
if SEED:
    for l in open(SEED):
        for r in json.loads(l)["pip"]:
            k = (r["x"], r["y"])
            if k not in done: r["source"] = "builder_pip_partial"; done[k] = r; o.write(json.dumps(r) + "\n")
todo = sorted(pts - set(done)); print("points", len(pts), "cached", len(pts & set(done)), "todo", len(todo), flush=True)
for i, (x, y) in enumerate(todo):
    p = {"geometry": f"{x},{y}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
         "outFields": "PropID,Situs", "returnGeometry": "false", "f": "json"}
    for a in range(5):
        try:
            resp = urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(p), timeout=60); b = resp.read(); d = json.loads(b)
            if "error" in d: raise ValueError(d["error"])
            break
        except Exception as e: print("retry", x, y, e, flush=True); time.sleep(5 * (a + 1))
    else: raise SystemExit(f"failed {x},{y}")
    o.write(json.dumps({"x": x, "y": y, "url": URL, "params": p, "status": resp.status, "sha256": hashlib.sha256(b).hexdigest(),
                        "fetched_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "parcels": [{"PropID": str(int(f["attributes"]["PropID"])) if f["attributes"]["PropID"] else None,
                                     "Situs": " ".join((f["attributes"]["Situs"] or "").split())} for f in d.get("features", [])]}) + "\n"); o.flush()
    if i % 200 == 0: print(i, flush=True)
    time.sleep(0.3)
print("DONE", flush=True)
