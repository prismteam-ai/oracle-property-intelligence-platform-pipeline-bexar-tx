#!/usr/bin/env python3
"""Turn one chunk of the PR #2 county CAR back into property ZIPs that `elephant-cli hash` turns into the same blocks.

Input: the chunk's blocks (a CAR body: varint section length, CID, bytes, repeated; no header) and the chunk's hash CSV
(property_cid, data-group schema, data-group root). For every property, every data group in CSV order:
  * a packed root ({entities, label, relationships}, elephant-cli src/packed.rs) is unpacked to the linked form:
    each relationship gets from/to links to its entities, the root links to the relationship blocks;
  * a linked root (the Seed) is followed through the CAR;
  * every block becomes a file: the root as <schema cid>.json, any other block as b_<cid>.json, and every link
    {"/": <cid>} becomes {"/": "./b_<cid>.json"} (hash resolves file pointers depth first and canonicalises, so the
    files give the same CIDs back; block JSON is written from json.loads, which keeps every number's exact value).
ZIPs are named <BCAD Property ID>.zip (the seed parcel's parcel_identifier), data/<file> inside, as the merge wrote.
usage: unpack_chunk.py <body.bin> <chunk.csv> <out dir> [--ids-out <ids.txt>]
"""
import base64, csv, json, mmap, os, sys, zipfile

ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def uvarint(b, i):
    n = s = 0
    while True:
        x = b[i]; i += 1
        n |= (x & 0x7F) << s; s += 7
        if x < 0x80:
            return n, i


m = None
index = {}


def load(body):
    """Index the CAR body (cid -> byte range); module globals so forked workers share them."""
    global m
    f = open(body, "rb")
    m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    i = 0
    while i < len(m):
        ln, j = uvarint(m, i)
        end = j + ln
        v, k = uvarint(m, j); codec, k = uvarint(m, k); hc, k = uvarint(m, k); hl, k = uvarint(m, k)
        k += hl
        cid = "b" + base64.b32encode(bytes(m[j:k])).decode().lower().rstrip("=")
        index.setdefault(cid, (k, end))
        i = end


def block(cid):
    a, b = index[cid]
    return json.loads(m[a:b])


def is_link(v):
    return isinstance(v, dict) and len(v) == 1 and isinstance(v.get("/"), str)


def to_files(v, files, blocks):
    """Replace every {"/": cid} by a file pointer, adding the linked block (and what it links) to files."""
    if is_link(v):
        c = v["/"]
        name = f"b_{c}.json"
        if name not in files:
            files[name] = None  # cycle guard
            files[name] = to_files(blocks[c] if c in blocks else block(c), files, blocks)
        return {"/": "./" + name}
    if isinstance(v, list):
        return [to_files(x, files, blocks) for x in v]
    if isinstance(v, dict):
        return {k: to_files(x, files, blocks) for k, x in v.items()}
    return v


def unpack(root):
    """packed.rs unpack: (linked root, {cid: block}) for the blocks below it."""
    ents = root.pop("entities")
    blocks = {c: e for c, e in ents.items()}
    rels = root.get("relationships") or {}

    def link(rel):
        rel = dict(rel)
        for end in ("from", "to"):
            if isinstance(rel.get(end), str):
                rel[end] = {"/": rel[end]}
        # the relationship block's CID is only needed as a unique file name; hash recomputes the real one
        key = f"r{len(blocks)}"
        blocks[key] = rel
        return {"/": key}

    for k, v in list(rels.items()):
        if v is None:
            continue
        rels[k] = [link(x) for x in v] if isinstance(v, list) else link(v)
    return root, blocks


def read_csv(csv_path):
    """property_cid -> [(schema, root cid)] in CSV order."""
    props = {}
    with open(csv_path) as fh:
        for r in csv.reader(fh):
            if not r or r[0] in ("property_cid", "propertyCid"):
                continue
            props.setdefault(r[0], []).append((r[1], r[2]))
    return props


def property_files(groups):
    """(BCAD Property ID, {file name: json}) of one property."""
    files = {}
    pid = None
    for schema, root_cid in groups:
        root = block(root_cid)
        if isinstance(root, dict) and "entities" in root:
            root, blocks = unpack(root)
        else:
            blocks = {}
        files[f"{schema}.json"] = to_files(root, files, blocks)
        if pid is None:  # the Seed comes first in the CSV: its parcel names the property
            got = {str(v["parcel_identifier"]) for v in files.values() if isinstance(v, dict) and "parcel_identifier" in v}
            if len(got) != 1:
                raise SystemExit(f"seed parcel ids {got}")
            pid = got.pop()
    if pid is None:
        raise SystemExit("no parcel_identifier")
    return pid, files


def write_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(files):
            z.writestr(zipfile.ZipInfo("data/" + n, ZIP_TIME), json.dumps(files[n], ensure_ascii=False), compress_type=zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    body, csv_path, out = sys.argv[1:4]
    ids_out = sys.argv[sys.argv.index("--ids-out") + 1] if "--ids-out" in sys.argv else None
    load(body)
    props = read_csv(csv_path)
    os.makedirs(out, exist_ok=True)
    ids = []
    for pc, groups in props.items():
        pid, files = property_files(groups)
        write_zip(os.path.join(out, f"{pid}.zip"), files)
        ids.append(pid)
    if len(set(ids)) != len(ids):
        raise SystemExit("two properties share a parcel_identifier")
    if ids_out:
        open(ids_out, "w").write("\n".join(ids) + "\n")
    print(json.dumps({"blocks": len(index), "properties": len(ids)}))
