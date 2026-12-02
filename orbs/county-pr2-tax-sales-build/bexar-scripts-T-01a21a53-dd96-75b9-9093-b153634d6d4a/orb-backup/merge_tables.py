#!/usr/bin/env python3
"""Merge per-chunk `export-tables` outputs (chunk CARs over contiguous ranges of the county's property order) into one
export laid out as a single `export-tables` run on the whole county CAR would lay it out (elephant-cli 94db3af,
src/tables.rs):
  rows       chunk 0's rows, then chunk 1's, ... per table: the single run's rows in its order (each chunk export walks
             its properties in the county order; `seen` dedup is checked county-wide after the merge, see below)
  parts      the CLI's rule: a row of estimated size s (8 + per cell: UTF-16 length of text, else 8) seals the open part
             first when held > 0 and held + s > cap, held = bytes written to the open part + pending estimate
  row groups after each property, when the pending estimate over all tables reaches 64 MiB, every table writes its
             pending rows as one row group (and at each seal)
  file       zstd level 3, the CLI's columns (OPTIONAL; text UTF8), key-value metadata elephant.county_root,
             elephant.manifest_url, elephant.part_size_bytes, elephant.table, elephant.part; no ARROW:schema
  tables.car the CountyTables document as the CLI writes it (compact JSON, sorted keys), dag-json CID, CARv1
Not reproduced: the Parquet writer itself (pyarrow, not parquet-rs; created_by differs), so the bytes, and with them a part boundary near
the cap, can differ from the CLI's. After writing, every table's key column (cid / relationship_cid) must be distinct
(the CLI exports each block once county-wide).
usage: merge_tables.py <county root> <out dir> <cap bytes> [--consume] <chunk export dir>...
"""
import bisect, hashlib, itertools, json, os, sys
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

DRAIN = 64 << 20
MANIFEST = "https://lexicon.elephant.xyz/api/manifest"
args = sys.argv[1:]
consume = "--consume" in args
args = [a for a in args if a != "--consume"]
ROOT, OUT, CAP, CHUNKS = args[0], args[1], int(args[2]), args[3:]

# ---- CIDs
B32 = "abcdefghijklmnopqrstuvwxyz234567"


def b32(b):
    bits = "".join(f"{x:08b}" for x in b)
    bits += "0" * (-len(bits) % 5)
    return "".join(B32[int(bits[i:i + 5], 2)] for i in range(0, len(bits), 5))


def uv(n):
    o = bytearray()
    while True:
        b = n & 0x7F; n >>= 7
        o.append(b | (0x80 if n else 0))
        if not n:
            return bytes(o)


def cid_bytes(code, data):
    return b"\x01" + uv(code) + b"\x12\x20" + hashlib.sha256(data).digest()


def cid_text(cb):
    return "b" + b32(cb)


def field(key, b):
    return bytes([key]) + uv(len(b)) + b


def unixfs_cid(path):
    """Kubo `add --cid-version=1 --raw-leaves` (Atlas scripts/unixfs.mjs): 262,144-byte raw leaves, dag-pb layers of 174."""
    nodes = []
    with open(path, "rb") as f:
        while True:
            c = f.read(262144)
            if not c and nodes:
                break
            nodes.append((cid_bytes(0x55, c), len(c), len(c)))
            if len(c) < 262144:
                break
    while len(nodes) > 1:
        nxt = []
        for i in range(0, len(nodes), 174):
            ch = nodes[i:i + 174]
            fb = sum(c[1] for c in ch)
            data = bytes([0x08, 2, 0x18]) + uv(fb) + b"".join(b"\x20" + uv(c[1]) for c in ch)
            links = b"".join(field(0x12, field(0x0A, c[0]) + field(0x12, b"") + b"\x18" + uv(c[2])) for c in ch)
            blk = links + field(0x0A, data)
            nxt.append((cid_bytes(0x70, blk), fb, len(blk) + sum(c[2] for c in ch)))
        nodes = nxt
    return cid_text(nodes[0][0])


# ---- the CLI's writer
class Sink:
    def __init__(self, path):
        self.f = open(path, "wb"); self.n = 0

    def write(self, b):
        self.f.write(b); self.n += len(b)

    def flush(self):
        self.f.flush()

    def close(self):
        self.f.close()

    @property
    def closed(self):
        return self.f.closed


class Writer:
    def __init__(self, name, schema):
        self.name, self.schema = name, schema.remove_metadata()
        self.slices, self.pending, self.open, self.parts, self.total = [], 0, None, [], 0

    def held(self):
        return (self.open[1].n if self.open else 0) + self.pending

    def push(self, tbl, S, a, b):
        """Rows a..b-1 of tbl (S: prefix sums of their sizes), sealing where the CLI would."""
        self.total += b - a
        while a < b:
            h = self.held()
            if h + S[b] - S[a] <= CAP or (h == 0 and b - a == 1):
                self.slices.append((tbl, a, b)); self.pending += S[b] - S[a]; return
            # first row i whose push would seal: held_i > 0 and held_i + s_i > cap, held_i = h + S[i] - S[a]
            i = bisect.bisect_right(S, CAP - h + S[a], a + 1, b + 1) - 1  # S[i+1] - S[a] + h > cap
            if h + S[i] - S[a] == 0:  # held 0: the first row of an empty part never seals; push it and go on
                self.slices.append((tbl, a, a + 1)); self.pending += S[a + 1] - S[a]; a += 1
                continue
            if i > a:
                self.slices.append((tbl, a, i)); self.pending += S[i] - S[a]
            self.seal()
            a = i
            if a < b:  # pushed after the seal (held 0), so never seals itself
                self.slices.append((tbl, a, a + 1)); self.pending += S[a + 1] - S[a]; a += 1

    def flush(self):
        if not self.slices:
            return
        if not self.open:
            d = os.path.join(OUT, self.name); os.makedirs(d, exist_ok=True)
            path = os.path.join(d, f"part-{len(self.parts):05d}.parquet")
            sink = Sink(path)
            meta = {"elephant.county_root": ROOT, "elephant.manifest_url": MANIFEST, "elephant.part_size_bytes": str(CAP),
                    "elephant.table": self.name, "elephant.part": str(len(self.parts))}
            w = pq.ParquetWriter(sink, self.schema, compression="zstd", compression_level=3,
                                 store_schema=False, write_page_index=False)
            w.add_key_value_metadata(meta)  # the CLI's keys in its order; no ARROW:schema
            self.open = [path, sink, w, 0]
        t = pa.concat_tables([tbl.slice(a, b - a) for tbl, a, b in self.slices]).cast(self.schema)
        self.open[2].write_table(t, row_group_size=max(1, t.num_rows))
        self.open[3] += t.num_rows
        self.slices, self.pending = [], 0

    def seal(self):
        self.flush()
        if not self.open:
            return
        path, sink, w, rows = self.open
        w.close(); sink.close()
        self.parts.append({"path": path, "rows": rows, "bytes": os.path.getsize(path)})
        self.open = None


def sizes(t):
    tot = pa.array([8] * t.num_rows, pa.int64())
    for col, f in zip(t.columns, t.schema):
        if pa.types.is_string(f.type) or pa.types.is_large_string(f.type):
            n = pc.add(pc.utf8_length(col), pc.count_substring_regex(col, pattern="[\\x{10000}-\\x{10FFFF}]"))
            tot = pc.add(tot, pc.fill_null(pc.cast(n, pa.int64()), 8))
        else:
            tot = pc.add(tot, 8)
    return [0] + list(itertools.accumulate(tot.to_pylist()))


os.makedirs(OUT, exist_ok=True)
writers, order = {}, []
for d in CHUNKS:
    names = sorted(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))
    files = {n: sorted(os.path.join(d, n, f) for f in os.listdir(os.path.join(d, n))) for n in names}
    tabs = {n: pa.concat_tables([pq.read_table(f) for f in fs]) for n, fs in files.items()}
    props = tabs["properties"].column("property_cid").to_pylist()
    pos = {p: i for i, p in enumerate(props)}
    runs, S = {}, {}
    for n, t in tabs.items():
        S[n] = sizes(t)
        if n == "properties":
            o = list(range(t.num_rows))
        else:
            o = [pos[p] for p in t.column("property_cid").to_pylist()]
        if any(o[i] > o[i + 1] for i in range(len(o) - 1)):
            raise SystemExit(f"{d}/{n}: rows not in property order")
        # run boundaries per property: start index of each property's rows
        runs[n] = (o, 0)
        if n not in writers:
            writers[n] = Writer(n, t.schema)
        elif writers[n].schema != t.schema.remove_metadata():
            raise SystemExit(f"{d}/{n}: schema differs from the earlier chunks'")
    # The CLI's push order within a property: properties row first, then the rest; a writer is created at its first
    # push. Within a property, each writer's seals depend only on its own rows; the drain is checked per property.
    active = list(tabs)
    ptr = {n: 0 for n in active}
    for p in range(len(props)):
        for n in active:
            o, _ = runs[n]
            a = ptr[n]
            if a < len(o) and o[a] == p:
                b = bisect.bisect_right(o, p, a)
                writers[n].push(tabs[n], S[n], a, b)
                ptr[n] = b
        if sum(w.pending for w in writers.values()) >= DRAIN:
            for w in writers.values():
                w.flush()
    for n in active:
        if ptr[n] != tabs[n].num_rows:
            raise SystemExit(f"{d}/{n}: {tabs[n].num_rows - ptr[n]} rows not placed")
    del tabs, runs, S
    if consume:
        for fs in files.values():
            for f in fs:
                os.remove(f)
    print(json.dumps({"chunk": d, "properties": len(props)}), flush=True)
for w in writers.values():
    w.seal()

# ---- each block once county-wide
for n, w in writers.items():
    key = next((k for k in ("relationship_cid", "cid") if k in w.schema.names), None)
    if key:
        col = pa.chunked_array([pq.read_table(p["path"], columns=[key]).column(0).combine_chunks() for p in w.parts])
        if pc.count_distinct(col).as_py() != len(col):
            raise SystemExit(f"{n}: a {key} appears twice")

tables = {}
for n in sorted(writers):
    w = writers[n]
    parts = [{"bytes": p["bytes"], "cid": {"/": unixfs_cid(p["path"])}, "rows": p["rows"]} for p in w.parts]
    if sum(p["rows"] for p in parts) != w.total:
        raise SystemExit(f"{n}: part rows {sum(p['rows'] for p in parts)} != {w.total}")
    tables[n] = {"parts": parts, "rows": w.total}
doc = json.dumps({"codec": "zstd", "county_root": {"/": ROOT}, "label": "CountyTables", "part_size_bytes": CAP,
                  "tables": tables, "version": 1}, sort_keys=True, separators=(",", ":")).encode()
cb = cid_bytes(0x0129, doc)
hdr = b"\xa2eroots\x81\xd8\x2a\x58" + bytes([len(cb) + 1]) + b"\x00" + cb + b"gversion\x01"
car = uv(len(hdr)) + hdr + uv(len(cb) + len(doc)) + cb + doc
open(os.path.join(OUT, "tables.car"), "wb").write(car)
print(json.dumps({"root": cid_text(cb), "countyRoot": ROOT, "parts": sum(len(t["parts"]) for t in tables.values()),
                  "tables": {n: {"rows": t["rows"], "parts": len(t["parts"])} for n, t in tables.items()}}))
