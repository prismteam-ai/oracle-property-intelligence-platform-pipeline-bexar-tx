import sys
sys.path.insert(0, "/home/user/workspace/repo/.amp/in/orb-backup/gaps/cosa")
from meta import get
seen = {}
for kw in ["permit", "permits", "demolition", "demo", "construction", "building", "right of way", "ROW", "inspection", "certificate of occupancy", "development", "DSD", "BSB", "dangerous", "remodel"]:
    start = 1
    while start > 0:
        d = get("https://www.arcgis.com/sharing/rest/search",
                {"f": "json", "q": f"orgid:g1fRTDLeMgspWrYp {kw}", "num": 100, "start": start})
        for it in d.get("results", []):
            seen.setdefault(it["id"], (it["type"], it["title"], it.get("url") or "", it.get("modified")))
        start = d.get("nextStart", -1)
        print(kw, d.get("total"), file=sys.stderr)
for k, (t, title, url, mod) in sorted(seen.items(), key=lambda x: x[1][1].lower()):
    print(f"{t}\t{title}\t{url}\t{k}")
