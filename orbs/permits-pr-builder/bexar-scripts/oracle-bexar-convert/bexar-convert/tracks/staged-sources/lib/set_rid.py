#!/usr/bin/env python3
"""Set each property_improvement's request_identifier to its source record key.

Elephant CLI 2 handler mode stamps every entity with the parcel identifier. As common/permit_rid.py
does for numbered permits, put back the record's own key: the permit number when the source prints
one, else the source key (TDHCA label + install date, TWDB tracking number, China Grove list key).
transform/handler.js writes property_improvement_<i> for permits[i-1], in order.

Usage: python3 -I set_rid.py <input.zip> <prop-dir>     # exit 1 on any mismatch
"""
import glob
import json
import os
import re
import sys
import zipfile


def main(argv):
    if len(argv) != 3:
        print("usage: set_rid.py <input.zip> <prop-dir>", file=sys.stderr)
        return 2
    permits = json.loads(zipfile.ZipFile(argv[1]).read("captures/permits.json"))
    files = glob.glob(os.path.join(argv[2], "property_improvement_*.json"))
    if len(files) != len(permits):
        print(f"set_rid: {len(files)} property_improvement files for {len(permits)} permits", file=sys.stderr)
        return 1
    for path in files:
        i = int(re.search(r"_(\d+)\.json$", path)[1])
        src = permits[i - 1]
        rec = json.load(open(path))
        if (rec.get("permit_number") or None) != (src["permit_number"] or None):
            print(f"set_rid: {os.path.basename(path)} permit_number differs from capture", file=sys.stderr)
            return 1
        rec["request_identifier"] = src["permit_number"] or src["source_record_id"]
        with open(path, "w") as f:
            json.dump(rec, f, indent=2)
    print(json.dumps({"property_improvement_files": len(files)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
