"""Write Browser-Flow-style seed files (parcel.json, address.json) per sample from the
published Atlas seed rows (published_seed.csv). Usage: seed_from_published.py <csv> <outdir>"""
import csv, json, os, sys
GIS = "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query"
def req(offset):
    return {"method": "GET", "url": GIS, "multiValueQueryString": {
        "f": ["json"], "geometryPrecision": ["7"], "orderByFields": ["OBJECTID ASC"],
        "outFields": ["*"], "outSR": ["4326"], "resultOffset": [offset],
        "resultRecordCount": ["1000"], "returnGeometry": ["true"], "where": ["1=1"]}}
src, out = sys.argv[1], sys.argv[2]
for r in csv.DictReader(open(src)):
    d = os.path.join(out, r["request_identifier"]); os.makedirs(d, exist_ok=True)
    sh = req(r["gis_offset"]); rid = r["request_identifier"]
    parcel = {"parcel_identifier": rid, "request_identifier": rid, "source_http_request": sh}
    addr = {"country_code": "US", "request_identifier": rid, "source_http_request": sh,
            "unnormalized_address": r["unnormalized_address"]}
    for k in ("city_name", "postal_code", "state_code"):
        if r[k]: addr[k] = r[k]
    json.dump(parcel, open(os.path.join(d, "parcel.json"), "w"))
    json.dump(addr, open(os.path.join(d, "address.json"), "w"))
