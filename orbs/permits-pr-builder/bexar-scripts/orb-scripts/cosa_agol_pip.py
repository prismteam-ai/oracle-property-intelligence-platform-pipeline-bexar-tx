"""Point-in-parcel (maps.bexar.org Parcels/MapServer/0, PropID+Situs only) for still-unlinked BuildSA rows found in COSA AGOL
Permits_Issued. Writes <out>/pip.jsonl (one line per permit, receipt fields included). usage: cosa_agol_pip.py <agol-pages> <out>"""
import glob, hashlib, json, os, sys, time, urllib.parse, urllib.request
import pyarrow.parquet as pq
H = os.path.expanduser("~"); PG, OUT = sys.argv[1:3]
URL = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
ag = {}
for f in glob.glob(f"{PG}/*.json"):
    for x in json.load(open(f))["features"]: ag.setdefault((x["attributes"]["Permit_Number"] or "").strip(), []).append(x["attributes"])
pi = pq.read_table(f"{H}/bexar-data/atlas/pi236/property_improvement.parquet", columns=["permit_number", "request_identifier"])
pub = {str(x).strip() for c in pi.column_names for x in pi.column(c).to_pylist() if x}
oe = {json.loads(l)["ap_number"] for l in open(f"{H}/bexar-data/converted10/_work/links-part7-buildsa.jsonl")}
done = {json.loads(l)["permit_number"] for l in open(f"{OUT}/pip.jsonl")} if os.path.exists(f"{OUT}/pip.jsonl") else set()
o = open(f"{OUT}/pip.jsonl", "a")
for l in open(f"{H}/bexar-data/converted6/_work/buildsa-p5/unlinked.jsonl"):
    r = json.loads(l); n = r["permit_number"]
    if n in pub or n in oe or n not in ag or n in done: continue
    pts = {(a["X_COORD"], a["Y_COORD"]) for a in ag[n] if a["X_COORD"] and a["Y_COORD"]}
    res = []
    for x, y in sorted(pts):
        p = {"geometry": f"{x},{y}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
             "outFields": "PropID,Situs", "returnGeometry": "false", "f": "json"}
        for a in range(5):
            try: b = urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(p), timeout=60).read(); d = json.loads(b); break
            except Exception: time.sleep(4 * (a + 1))
        else: raise SystemExit("failed " + n)
        res.append({"x": x, "y": y, "url": URL, "params": p, "status": 200, "sha256": hashlib.sha256(b).hexdigest(),
                    "parcels": [{"PropID": str(int(f["attributes"]["PropID"])) if f["attributes"]["PropID"] else None,
                                 "Situs": " ".join((f["attributes"]["Situs"] or "").split())} for f in d.get("features", [])]})
        time.sleep(0.25)
    o.write(json.dumps({"permit_number": n, "buildsa": r, "agol": ag[n], "pip": res}) + "\n"); o.flush()
open(f"{OUT}/DONE", "w").write("ok")
