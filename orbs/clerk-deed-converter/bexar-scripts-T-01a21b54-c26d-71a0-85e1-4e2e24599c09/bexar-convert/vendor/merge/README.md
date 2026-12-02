# Bexar County merge

Combines the per-property County-group outputs of the Bexar tracks into the record set that
replaces the published `TX/bexar/county` archive. Run it after the BCAD and Clerk transforms
and before `elephant-cli validate`/`hash`.

- `merge_county.py`: BCAD output + optional Clerk ZIP + optional published shapes → one
  property directory. Rules are in the module docstring:
  - a Clerk-confirmed deed replaces BCAD's;
  - every record keeps its own `source_http_request`;
  - published shapes stay on the same property via `parcel_has_geometry`;
  - anything no root reaches is removed.
- `published_shapes.py`: exports the published shapes (geometry, parcel_has_geometry and
  parcel table parts) to the JSONL `merge_county.py --geometry` reads. Needs `pyarrow`.

- `published_records.py`: rebuilds published records from the published table parts.
  - `carry`: one directory per published property BCAD does not cover (IDs missing from the
    account list, placeholder IDs ≤ 0, ID 9999), with every record, link, shape and both roots.
  - `seeds`: the published seed `parcel`/`address` for accounts already in Atlas.
  - `verify`: hashes rebuilt properties and compares their County and Seed root CIDs with
    the published `properties` table.
  - Rebuild rule: keep a null only for a key the class schema requires; drop other nulls.
    Keeping every null, or dropping every null, changes the CIDs.
- `../bcad/scripts/swap_seeds.py`: builds transform inputs from captures with the published
  seed swapped in for accounts already in Atlas, so property CIDs match. The capture itself is
  not changed.

```bash
python3 published_records.py carry  <tables> accounts.csv <schemas> carry/
python3 published_records.py seeds  <tables> accounts.csv <schemas> published-seeds.jsonl
python3 published_records.py verify <tables> carry/ elephant-cli --sample 500
python3 merge_county.py batch <bcad_samples_dir> <out_dir> --clerk-root <clerk_zips_dir> \
    --geometry published-shapes.jsonl --carry-forward carry/
python3 merge_county.py batch <bcad_samples_dir> <out_dir> --clerk-root <clerk_zips_dir> --geometry published-shapes.jsonl
python3 merge_county.py property <bcad_dir>/<id> <out_dir>/<id> --clerk <id>.zip --geometry published-shapes.jsonl
```

`batch` writes `merge-report.json`: replaced and added deeds, shapes carried, shapes refused
(seed mismatch) and shapes whose property has no BCAD output, plus pruned files by class.

## Tests

```bash
ELEPHANT_CLI=~/bexar-data/bin/elephant-cli python3 -m unittest discover -s skills/use-oracle/runtime/counties/bexar/merge -v
```

10 tests through the CLI and `merge_property`/`batch`:
- deed replacement by instrument number and by volume/page;
- unmatched Clerk deeds are added;
- owner and grantee files left without an edge are removed, as are relationship files no
  root lists;
- shapes go only onto the same property;
- carried-forward properties are copied byte for byte with their shapes, and may not
  shadow a BCAD property;
- with `ELEPHANT_CLI` set, the merged output validates and 348368's published shape hashes to
  its published geometry and `parcel_has_geometry` CIDs.

On the 28 pilot properties the module reproduces the pilot merge's County and Seed CIDs.
