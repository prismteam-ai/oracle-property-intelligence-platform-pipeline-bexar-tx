import glob, json, sys
want = set(sys.argv[2:])
for f in glob.glob(f"{sys.argv[1]}/*.json"):
    for x in json.load(open(f))["features"]:
        a = x["attributes"]; p = (a.get("PropID") or "").split(".")[0]
        if p in want: print(p, a.get("Address"), a.get("ZIPCode"), a.get("Situs_unit"))
