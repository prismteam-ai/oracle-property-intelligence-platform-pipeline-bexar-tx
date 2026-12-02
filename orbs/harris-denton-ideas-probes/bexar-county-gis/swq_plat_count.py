import json, time, urllib.request, urllib.parse
UA = "ElephantAtlasFeasibility/1.0 (research; contact via elephant.xyz)"
def get(url, params):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
    return json.load(urllib.request.urlopen(req, timeout=60))
S = "https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query"
M = "https://maps.bexar.org/arcgis/rest/services/PW/BxCoOpenGov/MapServer/0/query"
plats = set()
for off in (0, 2000):
    j = get(S, {"where": "PLAT_ID<>''", "outFields": "PLAT_ID", "returnGeometry": "false", "resultOffset": off, "resultRecordCount": 2000, "f": "json"})
    plats |= {f["attributes"]["PLAT_ID"].strip() for f in j.get("features", []) if f["attributes"]["PLAT_ID"]}
    time.sleep(1)
plats = sorted(plats)
print("distinct SWQ plat ids", len(plats), plats[:5])
print("BxCoMAT total", get(M, {"where": "1=1", "returnCountOnly": "true", "f": "json"}))
print("BxCoMAT with PLAT_NBR", get(M, {"where": "PLAT_NBR IS NOT NULL AND PLAT_NBR<>''", "returnCountOnly": "true", "f": "json"}))
s = get(M, {"where": "PLAT_NBR IS NOT NULL", "outFields": "PropID,PLAT_NBR,Address,City,PLAT_RCRD_DT", "returnGeometry": "false", "resultRecordCount": 3, "f": "json"})
print("sample", [f["attributes"] for f in s.get("features", [])])
total = 0
for i in range(0, len(plats), 150):
    chunk = plats[i:i+150]
    w = "PLAT_NBR IN (" + ",".join("'%s'" % p.replace("'", "") for p in chunk) + ")"
    r = get(M, {"where": w, "returnCountOnly": "true", "f": "json"})
    total += r.get("count", 0)
    time.sleep(1)
print("BxCoMAT properties on SWQ-permitted plats", total)
