#!/usr/bin/env python3
"""Local BCAD situs index from a read-only copy of the published Atlas TX/bexar/county tables.

Replaces per-row map (GIS) queries in the Bexar permit linkers. Built from three Parquet
tables of the published county group, fetched by part CID into one directory:
  county_address.parquet, county_address_has_parcel.parquet, county_parcel.parquet
The seed address of each parcel (address_has_parcel from -> to) gives one situs per BCAD
Property ID: the published `unnormalized_address`, which is the county GIS `Situs` the
group was built from. Property IDs <= 0 (GIS placeholders) are left out, as the GIS
linker did (PropID > 0).

  python3 -I atlas_index.py <tables-dir> <out.tsv>
      writes `<street part> <zip> <prop_id> <property_cid>` rows (TAB separated) — the
      situs file the San Antonio build (`build-prepared.py --situs`) reads.

Library use (city linker): `AtlasIndex(tables_dir)` with `.by_prop_id(pid)` and
`.situs_candidates(number, first_core_word)`, both returning {prop_id, geo_id, situs}.
The published county group has no Geo ID column, so `geo_id` is always None.
"""
import collections
import os
import sys

import pyarrow.parquet as pq

TABLES = ("county_address", "county_address_has_parcel", "county_parcel")


def _rows(tables_dir):
    for t in TABLES:
        if not os.path.exists(os.path.join(tables_dir, t + ".parquet")):
            raise SystemExit(f"missing {t}.parquet in {tables_dir}")
    addr = pq.read_table(os.path.join(tables_dir, "county_address.parquet"),
                         columns=["cid", "unnormalized_address", "postal_code", "property_cid"])
    addr = dict(zip(addr.column("cid").to_pylist(),
                    zip(addr.column("unnormalized_address").to_pylist(), addr.column("postal_code").to_pylist(),
                        addr.column("property_cid").to_pylist())))
    par = pq.read_table(os.path.join(tables_dir, "county_parcel.parquet"), columns=["cid", "parcel_identifier"])
    par = dict(zip(par.column("cid").to_pylist(), par.column("parcel_identifier").to_pylist()))
    rel = pq.read_table(os.path.join(tables_dir, "county_address_has_parcel.parquet"), columns=["from_cid", "to_cid"])
    for frm, to in zip(rel.column("from_cid").to_pylist(), rel.column("to_cid").to_pylist()):
        a, pid = addr.get(frm), par.get(to)
        if not a or not pid or not a[0]:
            continue
        try:
            if int(pid) <= 0:
                continue
        except ValueError:
            continue
        yield str(pid), " ".join(a[0].split()), (a[1] or "").strip(), a[2]


class AtlasIndex:
    def __init__(self, tables_dir):
        self.prop = {}
        self.by_start = collections.defaultdict(list)
        for pid, situs, _zip, _cid in _rows(tables_dir):
            rec = {"prop_id": pid, "geo_id": None, "situs": situs}
            self.prop.setdefault(pid, []).append(rec)
            toks = situs.upper().split(",")[0].split()
            if len(toks) >= 2:
                self.by_start[(toks[0], toks[1])].append(rec)

    def by_prop_id(self, pid):
        return self.prop.get(str(int(pid)), [])

    def situs_candidates(self, number, first_core_word):
        """Parcels whose situs starts with '<number> <first core word>' — the local equivalent
        of the GIS query `Situs LIKE '<number> <word>%'` (then filtered with same_street)."""
        return self.by_start.get((number.upper(), first_core_word.upper()), [])


def write_situs_tsv(tables_dir, out):
    n = 0
    with open(out, "w") as f:
        for pid, situs, z, cid in _rows(tables_dir):
            f.write(f"{situs.split(',')[0].strip()}\t{z}\t{pid}\t{cid}\n")
            n += 1
    return n


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    print(write_situs_tsv(sys.argv[1], sys.argv[2]), "situs rows")
