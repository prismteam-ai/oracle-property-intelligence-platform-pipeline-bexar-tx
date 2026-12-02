import json, sys
sys.path.insert(0, "/home/user/workspace/repo/.amp/in/orb-backup/gaps/cosa")
from meta import get, BASE
# usage: dump.py Service/layer oidfield outfields outpath
path, oid, fields, out = sys.argv[1:5]
u = f"{BASE}/{path.split('/')[0]}/FeatureServer/{path.split('/')[1]}/query"
rows, off = [], 0
while True:
    d = get(u, {"f": "json", "where": "1=1", "outFields": fields, "returnGeometry": "false",
                "orderByFields": oid, "resultOffset": off, "resultRecordCount": 2000})
    feats = d.get("features", [])
    if "error" in d:
        print(d); break
    rows += [f["attributes"] for f in feats]
    off += len(feats)
    if not feats or not d.get("exceededTransferLimit"):
        break
json.dump(rows, open(out, "w"))
print(path, len(rows))
