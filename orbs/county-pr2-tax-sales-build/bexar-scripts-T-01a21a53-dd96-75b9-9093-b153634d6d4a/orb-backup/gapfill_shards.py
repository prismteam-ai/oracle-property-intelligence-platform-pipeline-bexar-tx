#!/usr/bin/env python3
"""Gap fill step 3: rewrite #197's CountyIndex for the changed County data-group roots and write the incremental CAR.

Fetches #197's index and its shard blocks (Filebase RPC block/get, each hash-checked), re-encodes every shard as
canonical dag-json and requires the unchanged shards to reproduce their CIDs before trusting the encoder, swaps the
County link of each changed property (hash CSV from the merged ZIPs), and writes a CARv1 whose root is the new index:
the new shards and index, plus every block of the changed properties from the hash CAR (minus its own shards/index).
usage: gapfill_shards.py <old index cid> <hash.csv> <hash car> <out car>
"""
import base64, csv, hashlib, json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
_e = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/bexar/filebase.env")) if "=" in l)
AUTH = "Bearer " + base64.b64encode(f"{_e['FILEBASE_ACCESS_KEY']}:{_e['FILEBASE_SECRET_KEY']}:{_e['FILEBASE_BUCKET']}".encode()).decode()
old_index, hcsv, hcar, out = sys.argv[1:5]


def uv(b, i):
    n = s = 0
    while True:
        x = b[i]; i += 1; n |= (x & 0x7F) << s; s += 7
        if x < 0x80:
            return n, i


def enc(n):
    o = bytearray()
    while True:
        x = n & 0x7F; n >>= 7
        o.append(x | 0x80 if n else x)
        if not n:
            return bytes(o)


def cid_bytes(c):
    return base64.b32decode(c[1:].upper() + "=" * (-len(c[1:]) % 8))


def cid_of(data, codec=0x0129):
    return "b" + base64.b32encode(enc(1) + enc(codec) + b"\x12\x20" + hashlib.sha256(data).digest()).decode().lower().rstrip("=")


def dag_json(o):  # canonical: keys sorted by bytes, no whitespace
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def get(c):
    last = None
    for a in range(8):
        try:
            req = urllib.request.Request(f"https://rpc.filebase.io/api/v0/block/get?arg={c}", method="POST", headers={"Authorization": AUTH})
            data = urllib.request.urlopen(req, timeout=120).read()
            if cid_bytes(c)[-32:] != hashlib.sha256(data).digest():
                raise RuntimeError(f"{c} does not hash to its CID")
            return data
        except Exception as e:
            last = e
    raise RuntimeError(f"{c}: {last}")


idx = json.loads(get(old_index))
shard_cids = [l["/"] for l in idx["shards"]]
with ThreadPoolExecutor(16) as ex:
    shards = list(ex.map(lambda c: json.loads(get(c)), shard_cids))
assert sum(len(s["properties"]) for s in shards) == idx["properties"], "index count != shard entries"

new_county = {r["propertyCid"]: r["dataCid"] for r in csv.DictReader(open(hcsv)) if r["dataGroupCid"] == COUNTY}
seed_of = {r["propertyCid"]: r["dataCid"] for r in csv.DictReader(open(hcsv)) if r["dataGroupCid"] == SEED}
blocks = {}  # cid -> bytes, new blocks only
hit, reproduced = 0, 0
new_shards = []
for c, s in zip(shard_cids, shards):
    if cid_of(dag_json(s)) == c:
        reproduced += 1
    else:
        sys.exit(f"shard {c} does not re-encode to its CID; encoder differs")
    changed = False
    for e in s["properties"]:
        p = e["property_cid"]["/"] if isinstance(e["property_cid"], dict) else e["property_cid"]
        if p in new_county:
            dg = e["data_groups"]
            assert dg[SEED]["/"] == seed_of[p], p
            assert COUNTY in dg, f"{p} has no County group in #197"
            dg[COUNTY] = {"/": new_county[p]}; hit += 1; changed = True
    if changed:
        b = dag_json(s); nc = cid_of(b); blocks[nc] = b; new_shards.append({"/": nc})
    else:
        new_shards.append({"/": c})
assert hit == len(new_county), f"{hit} of {len(new_county)} changed properties found in the shards"
assert cid_of(dag_json(idx)) == old_index, "index does not re-encode to its CID"
idx["shards"] = new_shards
ib = dag_json(idx); root = cid_of(ib); blocks[root] = ib

# changed properties' blocks from the hash CAR, without that CAR's own shard/index blocks
car = open(hcar, "rb").read()
hl, i = uv(car, 0); i += hl
prop_blocks = {}
while i < len(car):
    ln, j = uv(car, i); end = j + ln
    v, k = uv(car, j); _, k = uv(car, k); _, k = uv(car, k); l2, k = uv(car, k); k += l2
    c = "b" + base64.b32encode(car[j:k]).decode().lower().rstrip("=")
    prop_blocks[c] = car[k:end]; i = end
# keep data-group blocks reachable from the changed properties: the County roots are packed (one block); the Seed
# DAGs are unchanged and already pinned, so only County roots and anything they link are needed
stack = list(new_county.values()); seen = set()
while stack:
    c = stack.pop()
    if c in seen:
        continue
    seen.add(c); blocks[c] = prop_blocks[c]
    if c.startswith("baguqeera"):
        def links(o):
            if isinstance(o, dict):
                if set(o) == {"/"} and isinstance(o["/"], str):
                    yield o["/"]
                else:
                    for x in o.values():
                        yield from links(x)
            elif isinstance(o, list):
                for x in o:
                    yield from links(x)
        stack += [l for l in links(json.loads(prop_blocks[c])) if l in prop_blocks]
for c, b in blocks.items():
    assert cid_of(b, uv(cid_bytes(c), 1)[0]) == c, c

rb = b"\x00" + cid_bytes(root)
hdr = b"\xa2eroots\x81\xd8*" + bytes([0x58, len(rb)]) + rb + b"gversion\x01"
with open(out, "wb") as f:
    f.write(enc(len(hdr)) + hdr)
    for c in [root] + [c for c in blocks if c != root]:
        cb = cid_bytes(c); f.write(enc(len(cb) + len(blocks[c])) + cb + blocks[c])
print(json.dumps({"old_index": old_index, "new_index": root, "shards": len(shards), "shards_reencoded": reproduced,
                  "shards_changed": sum(1 for a, b in zip(shard_cids, new_shards) if a != b["/"]),
                  "properties_swapped": hit, "index_properties": idx["properties"], "car_blocks": len(blocks),
                  "car_bytes": os.path.getsize(out)}))
