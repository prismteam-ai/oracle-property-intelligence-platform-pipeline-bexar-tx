#!/usr/bin/env python3
"""Set each property_improvement's request_identifier to its permit number.

Operator default (2026-11-26): a Bexar permit's request_identifier is its permit number,
as in the published TX/bexar/property_improvement group. Elephant CLI 2 handler mode
stamps every entity with the parcel's identifier (the BCAD Property ID), so run this on
the transform output before `elephant-cli validate` and `hash`. Only
`property_improvement_*.json` files change; Seed, property and relationship files keep
the BCAD Property ID. A record without a permit number is left unchanged and counted.

Usage: python3 -I permit_rid.py <props-dir>      # <props-dir>/<prop_id>/*.json
Prints one JSON summary; exits 1 when a property_improvement has no permit number.
"""
import glob
import json
import os
import sys


def apply(props_dir):
    summary = {"property_improvement_files": 0, "set_to_permit_number": 0,
               "already_permit_number": 0, "missing_permit_number": []}
    for path in sorted(glob.glob(os.path.join(props_dir, "*", "property_improvement_*.json"))):
        summary["property_improvement_files"] += 1
        with open(path) as f:
            record = json.load(f)
        permit = str(record.get("permit_number") or "").strip()
        if not permit:
            summary["missing_permit_number"].append(os.path.relpath(path, props_dir))
        elif record.get("request_identifier") == permit:
            summary["already_permit_number"] += 1
        else:
            record["request_identifier"] = permit
            with open(path, "w") as f:
                json.dump(record, f, indent=2)
            summary["set_to_permit_number"] += 1
    return summary


def main(argv):
    if len(argv) != 2 or not os.path.isdir(argv[1]):
        print("usage: permit_rid.py <props-dir>", file=sys.stderr)
        return 2
    summary = apply(argv[1])
    print(json.dumps(summary))
    return 1 if summary["missing_permit_number"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
