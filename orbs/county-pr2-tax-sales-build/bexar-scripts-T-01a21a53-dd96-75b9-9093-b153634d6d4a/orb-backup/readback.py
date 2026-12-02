"""Hashed readback from https://ipfs.filebase.io of an uploaded archive and its tables.
archive: root (CountyIndex), first and last shard, Seed and County blocks of the first and last property; each block's
sha256 must reproduce its CID (dag-json 0x0129). tables: root (label CountyTables, county_root = archive root) and the
top block of every part (raw 0x55 or dag-pb 0x70). Exit 1 on any mismatch.
usage: readback.py <archive root> <tables root>
"""
import base64, hashlib, json, subprocess, sys, time

GW = "https://ipfs.filebase.io/ipfs/"
PREFIX = {"baguqeera": bytes([1, 0xa9, 2, 0x12, 0x20])}


def get(cid):
    for attempt in range(6):
        p = subprocess.run(["curl", "-fsS", "-m", "300", GW + cid + "?format=raw"], capture_output=True)
        if p.returncode == 0:
            return p.stdout
        time.sleep(20)
    raise SystemExit(f"cannot fetch {cid}: {p.stderr[-200:]}")


def cid_of(b, code):
    pre = {0x0129: bytes([1, 0xa9, 2, 0x12, 0x20]), 0x55: bytes([1, 0x55, 0x12, 0x20]), 0x70: bytes([1, 0x70, 0x12, 0x20])}[code]
    return "b" + base64.b32encode(pre + hashlib.sha256(b).digest()).decode().lower().rstrip("=")


def check(cid, code=0x0129):
    b = get(cid)
    got = cid_of(b, code)
    if got != cid:
        raise SystemExit(f"readback mismatch: {cid} hashes to {got}")
    return b


root, troot = sys.argv[1:3]
out = []
idx = json.loads(check(root))
assert idx["label"] == "CountyIndex"
out.append(f"archive root {root}: CountyIndex, {idx['properties']} properties, {len(idx['shards'])} shards, hash OK")
for name, s in (("first", idx["shards"][0]), ("last", idx["shards"][-1])):
    sh = json.loads(check(s["/"]))
    out.append(f"{name} shard {s['/']}: {len(sh['properties'])} properties, hash OK")
    for which, p in (("first", sh["properties"][0]), ("last", sh["properties"][-1])):
        for g, c in p["data_groups"].items():
            check(c["/"])
        out.append(f"  {which} property {p['property_cid']['/']}: {len(p['data_groups'])} data-group roots hash OK")
t = json.loads(check(troot))
assert t["label"] == "CountyTables" and t["county_root"]["/"] == root, (t.get("label"), t.get("county_root"))
n = 0
for name, v in t["tables"].items():
    for p in v["parts"]:
        c = p["cid"]["/"]
        check(c, 0x70 if c.startswith("bafy") else 0x55)
        n += 1
out.append(f"tables root {troot}: CountyTables, county_root = archive root, {len(t['tables'])} tables, {n} parts read back by CID, all hash OK")
print("\n".join(out))
