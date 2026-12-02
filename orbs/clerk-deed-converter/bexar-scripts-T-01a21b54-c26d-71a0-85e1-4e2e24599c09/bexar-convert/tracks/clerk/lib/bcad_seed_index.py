#!/usr/bin/env python3
"""Extract the BCAD account-list seed (parcel.json + address.json) of every BCAD capture zip.

Streams a capture tar (path, or "-" for stdin) like bcad_deed_index.py and writes one JSON line per
property: {"prop_id", "parcel": <parcel.json>, "address": <address.json>}. Zips are never written.
Usage: bcad_seed_index.py <tar|-> <out.jsonl> [workers]
"""
import io
import json
import os
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # run with -I: add this lib dir only
from bcad_deed_index import members  # noqa: E402


def extract(args):
    member, _mtime, _label, data = args
    prop = member.rsplit("/", 1)[-1][:-4]
    zf = zipfile.ZipFile(io.BytesIO(data))
    return json.dumps({"prop_id": prop, "parcel": json.loads(zf.read("parcel.json")),
                       "address": json.loads(zf.read("address.json"))}, separators=(",", ":"))


def main():
    src, out = sys.argv[1:3]
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    with open(out, "w") as fh, ProcessPoolExecutor(workers) as ex:
        for line in ex.map(extract, members(src, "seed"), chunksize=256):
            fh.write(line + "\n")


if __name__ == "__main__":
    main()
