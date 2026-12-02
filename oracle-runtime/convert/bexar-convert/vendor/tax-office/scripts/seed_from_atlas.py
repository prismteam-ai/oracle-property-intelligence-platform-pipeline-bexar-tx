"""Write the published Atlas Seed (parcel.json, address.json) and County property.json for each
sample account from rows read out of the published Bexar tables (published_rows.json).
Usage: seed_from_atlas.py <published_rows.json> <samples.csv> <outdir>"""
import csv, json, os, sys
rows, samples, out = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3]
DROP = {"cid", "property_cid", "data_group_cid"}
def rec(r):
    d = {k: v for k, v in r.items() if k not in DROP and v is not None}
    d["source_http_request"] = json.loads(d["source_http_request"])
    return d
for s in csv.DictReader(open(samples)):
    rid = s["prop_id"]; d = os.path.join(out, rid); os.makedirs(d, exist_ok=True)
    parcel = [r for r in rows["parcel"] if r["request_identifier"] == rid]
    prop = [r for r in rows["property"] if r["request_identifier"] == rid]
    # Seed address: the address row that shares the parcel's seed CID set (the one with country_code; the other is the owner mailing address)
    seed_addr = [r for r in rows["address"] if r["request_identifier"] == rid and r.get("country_code") is not None]
    assert len(parcel) == 1 and len(prop) == 1 and len(seed_addr) == 1, (rid, len(parcel), len(prop), len(seed_addr))
    p = rec(parcel[0]); a = rec(seed_addr[0])
    # Same key order as the published seed builder (BCAD track seed_from_published.py)
    p = {k: p[k] for k in ("parcel_identifier", "request_identifier", "source_http_request")}
    a = {**{k: a[k] for k in ("country_code", "request_identifier", "source_http_request", "unnormalized_address")},
         **{k: a[k] for k in ("city_name", "postal_code", "state_code") if k in a}}
    json.dump(p, open(os.path.join(d, "parcel.json"), "w"))
    json.dump(a, open(os.path.join(d, "address.json"), "w"))
    json.dump(rec(prop[0]), open(os.path.join(d, "property.json"), "w"))
    json.dump({"property_cid": prop[0]["property_cid"], "property_record_cid": prop[0]["cid"],
               "parcel_cid": parcel[0]["cid"], "address_cid": seed_addr[0]["cid"]},
              open(os.path.join(d, "published_cids.json"), "w"))
print("ok")
