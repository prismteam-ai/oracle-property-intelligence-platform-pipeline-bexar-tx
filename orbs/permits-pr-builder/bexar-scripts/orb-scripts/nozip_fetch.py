"""Fetch evidence for Oracle check (b) on the no-zip situs rule: parcel centroids (County BxCoMAT layer,
PropID/Longitude/Latitude/City/ZIPCode only, no owner fields) and 2020 ZCTA polygons around them (TIGERweb).
usage: nozip_fetch.py <links.jsonl> <raw-dir>    writes raw files + receipts.jsonl"""
import hashlib, json, os, sys, time, urllib.parse, urllib.request

LINKS, RAW = sys.argv[1], sys.argv[2]; os.makedirs(RAW, exist_ok=True)
rec = open(os.path.join(RAW, "receipts.jsonl"), "a")


def get(url, params, name):
    full = url + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers={"User-Agent": "bexar-permits-check"}), timeout=120) as r:
                b, status = r.read(), r.status
            break
        except Exception as e:  # transient gateway errors
            if attempt == 4: raise
            time.sleep(5 * (attempt + 1))
    open(os.path.join(RAW, name), "wb").write(b)
    rec.write(json.dumps({"file": name, "url": url, "params": params, "status": status, "sha256": hashlib.sha256(b).hexdigest(),
                          "bytes": len(b), "fetched_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
    return json.loads(b)


pids = sorted({json.loads(l)["pid"] for l in open(LINKS)}, key=int)
PAR = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
import shapely.geometry as sg
pts = {}
for i in range(0, len(pids), 50):
    chunk = pids[i:i + 50]
    d = get(PAR, {"where": f"PropID IN ({','.join(chunk)})", "outFields": "PropID,Situs", "returnGeometry": "true",
                  "outSR": "4326", "maxAllowableOffset": "0.00001", "f": "geojson"}, f"parcels_{i:05d}.geojson")
    for f in d.get("features", []):
        p_ = str(int(f["properties"]["PropID"]))
        g = sg.shape(f["geometry"]); pts.setdefault(p_, []).append(g)
    time.sleep(1)
lons, lats = [], []
for gs in pts.values():
    for g in gs:
        x0, y0, x1, y1 = g.bounds; lons += [x0, x1]; lats += [y0, y1]
env = f"{min(lons) - .05},{min(lats) - .05},{max(lons) + .05},{max(lats) + .05}"
Z = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/1/query"
off, n = 0, 0
while True:
    d = get(Z, {"geometry": env, "geometryType": "esriGeometryEnvelope", "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
                "outFields": "ZCTA5", "outSR": "4326", "returnGeometry": "true", "resultOffset": off, "resultRecordCount": 50,
                "f": "geojson"}, f"zcta_{off:04d}.geojson")
    k = len(d.get("features", [])); n += k
    if k < 50: break
    off += 50; time.sleep(1)
print(json.dumps({"pids": len(pids), "parcels_found": len(pts), "zcta_features": n}))
