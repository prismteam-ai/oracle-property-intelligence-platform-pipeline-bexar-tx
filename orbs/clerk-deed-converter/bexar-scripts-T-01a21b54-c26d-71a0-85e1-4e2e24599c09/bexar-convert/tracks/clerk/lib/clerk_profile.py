#!/usr/bin/env python3
"""Profile the full Clerk capture: rows per page vs receipt, docType, instrument/volume-page coverage.
Usage: clerk_profile.py <clerk_dir>"""
import collections
import glob
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor


def one(path):
    rec = json.load(open(path))
    c = collections.Counter()
    c["pages"] += 1
    if not rec.get("ready"):
        c["not_ready"] += 1
        return c, []
    o = json.loads(gzip.open(os.path.join(CLERK, rec["file"])).read())
    data = o["payload"]["data"]
    rows = [data["byHash"][str(k)] for k in data["byOrder"]]
    c["rows"] += len(rows)
    if len(rows) != rec["rows"]:
        c["rows_mismatch_receipt"] += 1
    keys = []
    for r in rows:
        c["dt:" + str(r.get("docType"))] += 1
        if str(r.get("docNumber") or "").strip():
            c["has_docNumber"] += 1
        if r.get("bookVolumePage") and r.get("bookVolumePage") != "--/--/--":
            c["has_vp"] += 1
        if r.get("parcel"):
            c["has_parcel"] += 1
        keys.append(str(r.get("docId")))
    return c, keys


def main():
    global CLERK
    CLERK = sys.argv[1]
    recs = sorted(glob.glob(os.path.join(CLERK, "receipts", "*", "*.json")))
    tot = collections.Counter()
    ids = collections.Counter()
    with ProcessPoolExecutor(16, initializer=init, initargs=(CLERK,)) as ex:
        for c, keys in ex.map(one, recs, chunksize=64):
            tot.update(c)
            ids.update(keys)
    tot["distinct_docId"] = len(ids)
    tot["docId_on_multiple_pages"] = sum(1 for v in ids.values() if v > 1)
    print(json.dumps(dict(sorted(tot.items())), indent=1))


def init(c):
    global CLERK
    CLERK = c


if __name__ == "__main__":
    main()
