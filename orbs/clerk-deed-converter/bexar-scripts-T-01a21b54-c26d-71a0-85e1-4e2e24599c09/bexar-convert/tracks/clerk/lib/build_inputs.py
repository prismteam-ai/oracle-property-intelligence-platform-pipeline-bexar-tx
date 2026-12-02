#!/usr/bin/env python3
"""Build one Transform v2 prepared ZIP per BCAD property that has at least one linked Clerk deed.

Same layout as the pilot (vendor/oracle-bexar/clerk/tools/build_inputs.py):
  parcel.json, address.json        BCAD account-list seed of the property (from its capture zip)
  captures.json                    names the two captures below
  captures/clerk-deeds.html        {"captures": [{source_http_request, receipt_sha256, rows}]}, one entry
                                   per Clerk results page (oldest recording day first), holding only
                                   the full, unchanged Clerk rows join.py linked to this property
  captures/bcad-deed-history.html  the property's BCAD deed-history rows from the deed index
                                   (prop_id, seq_num, deed_num, deed_book_id, deed_book_page, deed_dt)
handler.js re-checks every row against the BCAD rows (linkEvidence), so the link rule is applied
twice. Fixed ZIP timestamps; reruns are byte-identical.

Usage: build_inputs.py <clerk_dir> <join_dir> <bcad-deed-index.jsonl> <bcad-seeds_dir> <out_dir> [workers]
"""
import collections
import glob
import gzip
import json
import multiprocessing as mp
import os
import sys
import zipfile

ZT = (1980, 1, 1, 0, 0, 0)
CLERK = PROPS = BCAD = SEEDS = RECEIPTS = OUT = None


def shard(p):
    return p[-3:].rjust(3, "0")


def zput(z, name, data):
    zi = zipfile.ZipInfo(name, ZT)
    zi.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(zi, data)


def work(k, n):
    mine = [p for p in PROPS if hash(p) % n == k]
    need = collections.defaultdict(set)
    for p in mine:
        for f, i in PROPS[p]:
            need[f].add(i)
    rows = {}
    for f, rec in RECEIPTS.items():
        if f not in need:
            continue
        d = json.loads(gzip.open(os.path.join(CLERK, f)).read())["payload"]["data"]
        order = d["byOrder"]
        for i in need[f]:  # kept as compact JSON text: parsed rows for ~1/48 of the links would not fit
            rows[(f, i)] = json.dumps(d["byHash"][str(order[i])], separators=(",", ":"))
        del d
    written = 0
    for p in mine:
        caps = collections.OrderedDict()
        for f, i in sorted(PROPS[p], key=lambda x: (RECEIPTS[x[0]]["day"], RECEIPTS[x[0]]["offset"], x[1])):
            caps.setdefault(f, []).append(rows[(f, i)])
        parts = []
        for f, rs in caps.items():
            req = {"method": RECEIPTS[f]["method"], "url": RECEIPTS[f]["url"],
                   "multiValueQueryString": RECEIPTS[f]["multiValueQueryString"]}
            parts.append('{"source_http_request":%s,"receipt_sha256":%s,"rows":[%s]}'
                         % (json.dumps(req), json.dumps(RECEIPTS[f]["sha256_without_token"]), ",".join(rs)))
        cl = '{"captures":[%s]}' % ",".join(parts)
        bcad = [{"prop_id": p, "seq_num": d["seq_num"], "deed_num": d["deed_num"], "deed_book_id": d["deed_book_id"],
                 "deed_book_page": d["deed_book_page"], "deed_dt": d["deed_dt"]} for d in BCAD[p]]
        seed = SEEDS[p]
        dst = os.path.join(OUT, shard(p), p + ".zip")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with zipfile.ZipFile(dst + ".tmp", "w") as z:
            zput(z, "parcel.json", json.dumps(seed["parcel"]))
            zput(z, "address.json", json.dumps(seed["address"]))
            zput(z, "captures.json", json.dumps({"captures": [
                {"name": "clerk-deeds", "path": "captures/clerk-deeds.html"},
                {"name": "bcad-deed-history", "path": "captures/bcad-deed-history.html"}]}))
            zput(z, "captures/clerk-deeds.html", cl)
            zput(z, "captures/bcad-deed-history.html", json.dumps(bcad))
        os.replace(dst + ".tmp", dst)
        written += 1
    return written


def main():
    global CLERK, PROPS, BCAD, SEEDS, RECEIPTS, OUT
    CLERK, join_dir, idx, seeds_dir, OUT = sys.argv[1:6]
    n = int(sys.argv[6]) if len(sys.argv) > 6 else os.cpu_count()
    PROPS = collections.defaultdict(list)
    for l in gzip.open(os.path.join(join_dir, "rows.jsonl.gz"), "rt"):
        r = json.loads(l)
        for p in r.get("links") or {}:
            PROPS[p].append((r["file"], r["i"]))
    PROPS = dict(PROPS)
    BCAD = {}
    for l in open(idx):
        r = json.loads(l)
        if r["prop_id"] in PROPS:
            BCAD[r["prop_id"]] = r.get("deeds") or []
    SEEDS = {}
    for f in glob.glob(os.path.join(seeds_dir, "*.jsonl")):
        for l in open(f):
            r = json.loads(l)
            if r["prop_id"] in PROPS:
                SEEDS[r["prop_id"]] = r
    missing = [p for p in PROPS if p not in SEEDS or p not in BCAD]
    if missing:
        raise SystemExit(f"{len(missing)} linked properties without a seed or deed history: {missing[:5]}")
    RECEIPTS = {}
    for f in glob.glob(os.path.join(CLERK, "receipts", "*", "*.json")):
        r = json.load(open(f))
        RECEIPTS[r["file"]] = r
    os.makedirs(OUT, exist_ok=True)
    chunks = 48
    with mp.get_context("fork").Pool(n, maxtasksperchild=1) as pool:
        total = sum(pool.starmap(work, [(k, chunks) for k in range(chunks)], chunksize=1))
    print(json.dumps({"prepared": total, "properties": len(PROPS)}))


if __name__ == "__main__":
    main()
