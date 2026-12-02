#!/usr/bin/env python3 -I
"""Summarize MGO raw responses: rows, distinct projects, distinct addresses, field fill rates.
Usage: python3 -I summarize.py [raw|raw-feasibility]"""
import collections, json, pathlib, re, sys

root = pathlib.Path(__file__).resolve().parent / (sys.argv[1] if len(sys.argv) > 1 else "raw")
norm = lambda a: re.sub(r"\s+", " ", (a or "").upper().strip())
out = {}
for city_dir in sorted(p for p in root.iterdir() if p.is_dir()):
    rows = []
    for f in sorted(city_dir.glob("*.json")):
        rows += json.loads(f.read_text()).get("data") or []
    ids = {r["projectID"] for r in rows}
    addrs = {(norm(r["projectAddress"]), (r.get("projectZip") or "")[:5]) for r in rows if norm(r["projectAddress"])}
    fill = {k: sum(1 for r in rows if (r.get(k) or "") not in ("",)) for k in
            ["projectNumber", "projectAddress", "projectZip", "parcelNumber", "dateCreated", "workType", "projectStatus", "projectDescription", "projectLat", "subdivision", "lot"]}
    parcels = collections.Counter(r.get("parcelNumber") for r in rows if r.get("parcelNumber"))
    dates = sorted(r["dateCreated"] for r in rows)
    out[city_dir.name] = {"files": len(list(city_dir.glob("*.json"))), "rows": len(rows), "distinct_projects": len(ids),
                          "distinct_addresses": len(addrs), "min_created": dates[0] if dates else None,
                          "max_created": dates[-1] if dates else None, "fill": fill, "top_parcel_values": parcels.most_common(3),
                          "top_work_types": collections.Counter(r["workType"] for r in rows).most_common(5)}
tot = {"rows": sum(v["rows"] for v in out.values()), "distinct_projects": sum(v["distinct_projects"] for v in out.values()),
       "distinct_addresses": sum(v["distinct_addresses"] for v in out.values())}
print(json.dumps({"cities": out, "total": tot}, indent=1))
