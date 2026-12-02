#!/usr/bin/env python3
"""Split #215's incremental CARs into pin-friendly import=car pieces, each rooted at one block whose children are
either in the same piece or already in the bucket (#197's DAG, kept by #197's recursive tables pin):
  archive: one CAR per changed shard (shard block + the new County roots it links), then the index block alone;
  tables:  one CAR per new Parquet part (its UnixFS DAG), then the tables block alone.
Every block is re-hashed to its CID. Writes <out>/<seq>-<kind>-<cid>.car and <out>/pieces.json (in upload order).
usage: pin215_pieces.py <gap-incr.car> <gap-tables.car> <out dir>
"""
import base64, hashlib, json, os, sys

arch, tabl, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)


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


def read(p):
    car = open(p, "rb").read(); hl, i = uv(car, 0); i += hl; bs = {}; order = []
    while i < len(car):
        ln, j = uv(car, i); end = j + ln
        v, k = uv(car, j); _, k = uv(car, k); _, k = uv(car, k); l2, k = uv(car, k); k += l2
        c = "b" + base64.b32encode(car[j:k]).decode().lower().rstrip("=")
        assert hashlib.sha256(car[k:end]).digest() == car[j:k][-32:], c
        bs[c] = car[k:end]; order.append(c); i = end
    return bs, order


def links_json(o):
    if isinstance(o, dict):
        if set(o) == {"/"} and isinstance(o["/"], str):
            yield o["/"]
        else:
            for v in o.values():
                yield from links_json(v)
    elif isinstance(o, list):
        for v in o:
            yield from links_json(v)


def links_pb(b):  # dag-pb PBNode: field 2 = PBLink, inside it field 1 = Hash
    i, out_ = 0, []
    while i < len(b):
        key, i = uv(b, i); ln, i = uv(b, i)
        if key >> 3 == 2:
            sub, j = b[i:i + ln], 0
            while j < len(sub):
                k2, j = uv(sub, j)
                if k2 & 7 == 2:
                    l3, j = uv(sub, j)
                    if k2 >> 3 == 1:
                        out_.append("b" + base64.b32encode(sub[j:j + l3]).decode().lower().rstrip("="))
                    j += l3
                else:
                    _, j = uv(sub, j)
        i += ln
    return out_


def kids(c, b):
    if c.startswith("bafkrei"):
        return []
    if c.startswith("bafybei"):
        return links_pb(b)
    return list(links_json(json.loads(b)))


def subtree(root, bs):
    seen, stack, order = set(), [root], []
    while stack:
        c = stack.pop()
        if c in seen or c not in bs:
            continue
        seen.add(c); order.append(c); stack += kids(c, bs[c])
    return order


def write(name, root, cids, bs):
    rb = b"\x00" + cid_bytes(root)
    hdr = b"\xa2eroots\x81\xd8*" + bytes([0x58, len(rb)]) + rb + b"gversion\x01"
    p = f"{out}/{name}"
    with open(p, "wb") as f:
        f.write(enc(len(hdr)) + hdr)
        for c in cids:
            cb = cid_bytes(c); f.write(enc(len(cb) + len(bs[c])) + cb + bs[c])
    return {"file": p, "root": root, "blocks": len(cids), "bytes": os.path.getsize(p)}


pieces = []
bs, order = read(arch)
index = order[0]
covered = {index}
for k, s in enumerate(l["/"] for l in json.loads(bs[index])["shards"]):
    if s in bs:
        t = subtree(s, bs); covered |= set(t)
        pieces.append(write(f"{len(pieces):03d}-shard{k:03d}-{s}.car", s, t, bs))
assert covered == set(bs), f"{len(set(bs) - covered)} archive blocks not under a changed shard"
pieces.append(write(f"{len(pieces):03d}-index-{index}.car", index, [index], bs))

tb, torder = read(tabl)
troot = torder[0]
tables = json.loads(tb[troot])  # dag-json
covered = {troot}
for name, t in sorted(tables["tables"].items()):
    for n, part in enumerate(t["parts"]):
        c = part["cid"]["/"]
        if c in tb:
            st = subtree(c, tb); covered |= set(st)
            pieces.append(write(f"{len(pieces):03d}-part-{name}-{n}-{c}.car", c, st, tb))
assert covered == set(tb), f"{len(set(tb) - covered)} tables blocks not under a new part"
pieces.append(write(f"{len(pieces):03d}-tables-{troot}.car", troot, [troot], tb))
json.dump(pieces, open(f"{out}/pieces.json", "w"), indent=1)
print(json.dumps({"pieces": len(pieces), "shards": sum("shard" in p["file"] for p in pieces),
                  "parts": sum("-part-" in p["file"] for p in pieces), "bytes": sum(p["bytes"] for p in pieces),
                  "largest": max(p["bytes"] for p in pieces)}))
