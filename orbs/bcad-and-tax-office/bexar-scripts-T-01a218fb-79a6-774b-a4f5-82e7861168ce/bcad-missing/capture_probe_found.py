"""capture_http.py for accounts found by ID probe (not in the advanced-search-zip export).

Identical to the collector except the seed files' source_http_request: parcel.json and address.json
cite the request that actually produced the record, the property-detail lookup
property-detail-data?PropertyId=<id>&Year=2026. The files keep the collector's fields otherwise.
Takes the same arguments as capture_http.py.
"""
import sys

sys.path.insert(0, "/home/user/bexar-bcad/bin")
import capture_http  # noqa: E402


def probe_seed(row):
    rid = row["request_identifier"]
    req = {"method": "GET", "url": capture_http.B + "property-detail-data",
           "multiValueQueryString": {"PropertyId": [rid], "Year": [row.get("seed_year") or "2026"]}}
    addr = {"country_code": "US", "request_identifier": rid, "source_http_request": req}
    if row["situs"].strip():
        addr["unnormalized_address"] = row["situs"].strip()
    return {"parcel.json": {"parcel_identifier": rid, "request_identifier": rid, "source_http_request": req},
            "address.json": addr}


capture_http.account_seed = probe_seed  # seed_bytes() looks it up in capture_http's globals
sys.argv = ["capture_http.py"] + sys.argv[1:]
capture_http.main()
