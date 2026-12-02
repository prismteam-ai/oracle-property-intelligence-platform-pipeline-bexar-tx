#!/usr/bin/env python3
"""Rebuild ~/bexar-data/converted/_work/published-seeds.jsonl (the sa-permits build's SEEDS input) from the
live Atlas TX/bexar/county tables: one line per property {parcel_identifier, property_cid, parcel, address},
each record reproduced with rebuild_published_pi.rebuild() so its dag-json CID equals the published `cid`.

Usage: build_seeds.py <county-tables-dir> <schema-dir> <out.jsonl>
"""
import collections, json, os, sys

sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/publish"))
import rebuild_published_pi as R  # noqa: E402


def main(cdir, schema_dir, out):
    st = collections.Counter()
    req = {c: R.required(schema_dir, c) for c in ("parcel", "address")}
    parcel = {r["property_cid"]: r for r in R.rows(os.path.join(cdir, "parcel.parquet"))}
    ahp = {r["property_cid"]: r for r in R.rows(os.path.join(cdir, "address_has_parcel.parquet"))}
    need = {(pc, r["from_cid"]) for pc, r in ahp.items()}
    addr = {}
    for r in R.rows(os.path.join(cdir, "address.parquet")):
        if (r["property_cid"], r["cid"]) in need:
            addr[(r["property_cid"], r["cid"])] = r
    tmp = out + ".tmp"
    with open(tmp, "w") as f:
        for pc, pr in parcel.items():
            a = ahp.get(pc)
            if not a or a["to_cid"] != pr["cid"] or (pc, a["from_cid"]) not in addr:
                st["no_seed_link"] += 1
                continue
            try:
                p = R.rebuild(pr, *req["parcel"], st, "parcel")
                ad = R.rebuild(addr[(pc, a["from_cid"])], *req["address"], st, "address")
            except SystemExit as e:
                st["not_reproduced"] += 1
                print(e, file=sys.stderr)
                continue
            f.write(json.dumps({"parcel_identifier": p["parcel_identifier"], "property_cid": pc, "parcel": p, "address": ad}) + "\n")
            st["written"] += 1
    os.replace(tmp, out)
    print(json.dumps(dict(st)))


if __name__ == "__main__":
    main(*sys.argv[1:4])
