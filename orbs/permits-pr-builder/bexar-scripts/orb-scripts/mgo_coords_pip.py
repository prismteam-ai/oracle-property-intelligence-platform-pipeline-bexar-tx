"""Atlas #245 check: do still-unlinked MGO rows carry projectLat/projectLng, and how many pass point-in-parcel
(maps.bexar.org Parcels/MapServer/0) plus the class A address agreement (number and street equal the parcel situs)?
Analysis only.  usage: mgo_coords_pip.py <out-dir> [--pip]"""
import glob, hashlib, json, os, re, sys, time, urllib.parse, urllib.request, collections
H = os.path.expanduser("~"); N = f"{H}/bexar-in/next"; OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, f"{H}/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib")
import addr_norm  # noqa: E402
cities = json.load(open(f"{H}/bexar-data/converted10/_work/staged-sources-7bx.json"))["mgo"]["cities"]
URL = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
def toks(s):
    t = addr_norm.norm(re.sub(r",.*$", "", " ".join(str(s or "").upper().split()))).split()
    return t if len(t) >= 2 and re.fullmatch(r"\d+[A-Z]?", t[0]) else None
c = collections.Counter(); todo = []
for cy in cities:
    d = os.path.dirname(cy["links"].rstrip("/")).rsplit("/", 1)[0]  # .../mgo-<city>
    linked = set()
    for f in (cy["links"], f"{d}/bx/links.jsonl"):
        if os.path.exists(f): linked |= {json.loads(l)["permit_number"] for l in open(f)}
    raw = {}
    for f in glob.glob(f"{cy['raw']}/*.json"):
        dd = json.load(open(f)); rows = dd if isinstance(dd, list) else dd.get("data") or []
        for r in rows:
            if isinstance(r, dict) and r.get("projectNumber"): raw.setdefault(str(r["projectNumber"]).strip(), r)
    for l in open(f"{d}/bx/unlinked_unmatched.jsonl"):
        u = json.loads(l); n = u["permit_number"]
        if n in linked: c[cy["name"] + ":linked_part7"] += 1; continue
        r = raw.get(n); c[cy["name"] + ":unlinked"] += 1
        if r is None: c[cy["name"] + ":no_raw"] += 1; continue
        try: lat, lng = float(r.get("projectLat") or 0), float(r.get("projectLng") or 0)
        except ValueError: lat = lng = 0
        if not (29 < lat < 30.2 and -99.2 < lng < -97.9): continue
        c[cy["name"] + ":with_coords"] += 1; todo.append((cy["name"], u, r, lng, lat))
print(json.dumps(dict(sorted(c.items())), indent=1)); print("with coords", len(todo))
if "--pip" not in sys.argv: sys.exit()
# 10-minute budget: every non-Cibolo row; Cibolo (mostly Guadalupe County) as a seeded random 300 to project from
import random
cib = [t for t in todo if t[0] == "Cibolo"]; todo = [t for t in todo if t[0] != "Cibolo"] + random.Random(245).sample(cib, min(300, len(cib)))
res = collections.Counter(); o = open(f"{OUT}/pip.jsonl", "w")
for name, u, r, x, y in todo:
    p = {"geometry": f"{x},{y}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
         "outFields": "PropID,Situs", "returnGeometry": "false", "f": "json"}
    for a in range(5):
        try: b = urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(p), timeout=60).read(); d = json.loads(b); break
        except Exception: time.sleep(4 * (a + 1))
    else: res["query_failed"] += 1; continue
    ps = [{"PropID": str(int(f["attributes"]["PropID"])) if f["attributes"]["PropID"] else None,
           "Situs": " ".join((f["attributes"]["Situs"] or "").split())} for f in d.get("features", [])]
    a = toks(u.get("address"))
    if len(ps) != 1: k = "no_parcel" if not ps else "several_parcels"
    elif not a: k = "pip_one_parcel:no_permit_number_street"
    else:
        s = toks(ps[0]["Situs"])
        k = "pip_one_parcel:classA_address_agrees" if s and s == a else "pip_one_parcel:address_differs"
    res[name + "|" + k] += 1; res[k] += 1
    o.write(json.dumps({"city": name, "permit_number": u["permit_number"], "address": u.get("address"), "lat": y, "lng": x,
                        "parcels": ps, "result": k, "sha256": hashlib.sha256(b).hexdigest()}) + "\n"); o.flush()
    time.sleep(0.2)
print(json.dumps(dict(sorted(res.items())), indent=1))
