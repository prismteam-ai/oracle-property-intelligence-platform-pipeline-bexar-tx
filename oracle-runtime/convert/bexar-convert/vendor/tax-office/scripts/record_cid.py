"""Local check: dag-json CID (CIDv1, codec 0x0129, sha2-256, base32) of link-free records,
compared with the CIDs the published Atlas tables carry. Usage: record_cid.py <samples-dir> <seeds-dir>"""
import base64, hashlib, json, os, sys
def cid(obj):
    b = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    raw = bytes([0x01, 0xa9, 0x02, 0x12, 0x20]) + hashlib.sha256(b).digest()
    return "b" + base64.b32encode(raw).decode().lower().rstrip("=")
ok = bad = 0
for rid in sorted(os.listdir(sys.argv[1])):
    pub = json.load(open(os.path.join(sys.argv[2], rid, "published_cids.json")))
    for f, k in (("property", "property_record_cid"), ("parcel", "parcel_cid"), ("address", "address_cid")):
        c = cid(json.load(open(os.path.join(sys.argv[1], rid, f + ".json"))))
        if c == pub[k]: ok += 1
        else: bad += 1; print("MISMATCH", rid, f, c, pub[k])
print(f"records matching published CID: {ok}/{ok + bad}")
