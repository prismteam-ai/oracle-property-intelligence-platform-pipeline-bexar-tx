#!/usr/bin/env python3
"""Merge per-part BCAD deed-history JSONL files into one index keyed by prop_id.

When a prop_id appears in more than one capture, the newest ok capture wins (by zip mtime);
every capture's member is still recorded under "also". Writes:
  <out>/bcad-deed-index.jsonl  one line per prop_id (sorted)
  <out>/bcad-deed-index.stats.json
Usage: merge_deed_index.py <parts_dir> <out_dir>
"""
import collections
import glob
import json
import os
import sys


def main():
    parts, out = sys.argv[1:3]
    best = {}
    also = collections.defaultdict(list)
    status = collections.Counter()
    zips = 0
    for path in sorted(glob.glob(os.path.join(parts, "*.jsonl"))):
        for line in open(path):
            r = json.loads(line)
            zips += 1
            status[r["status"]] += 1
            p = r["prop_id"]
            also[p].append(f'{r["source"]}:{r["member"]}')
            cur = best.get(p)
            rank = (r["status"] == "ok", r["mtime"])
            if cur is None or rank > (cur["status"] == "ok", cur["mtime"]):
                best[p] = r
    rows = with_deeds = with_num = with_vp = 0
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "bcad-deed-index.jsonl"), "w") as fh:
        for p in sorted(best, key=lambda s: (len(s), s)):
            r = best[p]
            if len(also[p]) > 1:
                r["also"] = [m for m in also[p] if m != f'{r["source"]}:{r["member"]}']
            d = r.get("deeds") or []
            rows += len(d)
            with_deeds += bool(d)
            with_num += sum(1 for x in d if x["deed_num"])
            with_vp += sum(1 for x in d if x["deed_book_id"] and x["deed_book_page"])
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
    stats = {
        "zips_read": zips,
        "zip_status": dict(status),
        "unique_prop_ids": len(best),
        "duplicate_prop_ids": sum(1 for v in also.values() if len(v) > 1),
        "properties_with_deeds": with_deeds,
        "deed_rows": rows,
        "deed_rows_with_instrument": with_num,
        "deed_rows_with_volume_page": with_vp,
    }
    json.dump(stats, open(os.path.join(out, "bcad-deed-index.stats.json"), "w"), indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
