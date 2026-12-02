import json, sys, time, urllib.request, urllib.parse
BASE = "https://services.arcgis.com/g1fRTDLeMgspWrYp/arcgis/rest/services"
last = [0.0]
def get(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    wait = 1.1 - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    last[0] = time.time()
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.load(r)

if __name__ == "__main__":
    for svc in sys.argv[1:]:
        s = get(f"{BASE}/{svc}/FeatureServer", {"f": "json"})
        for lyr in s.get("layers", []) + s.get("tables", []):
            u = f"{BASE}/{svc}/FeatureServer/{lyr['id']}"
            m = get(u, {"f": "json"})
            c = get(u + "/query", {"f": "json", "where": "1=1", "returnCountOnly": "true"})
            print(f"== {svc}/{lyr['id']} {m.get('name')} type={m.get('type')} count={c.get('count')} maxRec={m.get('maxRecordCount')} edit={m.get('editingInfo',{}).get('lastEditDate')}")
            print("   desc:", (m.get('description') or '')[:300].replace('\n', ' '))
            print("   fields:", ", ".join(f"{f['name']}({f['type'].replace('esriFieldType','')})" for f in m.get("fields", [])))
