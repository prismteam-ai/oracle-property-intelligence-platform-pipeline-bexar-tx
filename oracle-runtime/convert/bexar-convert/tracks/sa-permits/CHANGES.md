# Changes relative to vendor/oracle-bexar/sa-permits (and common/)

Unchanged and used in place: `transform/handler.js`, `scripts/add-seed.py`, `scripts/xlsx_rows.py`,
`common/atlas_index.py` (`write_situs_tsv`), `common/permit_rid.py`.

`build` (replaces `scripts/sa_dedupe.py` + `scripts/build-prepared.py` + `scripts/fetch-published.py`):

1. Reads only `state.json` windows with status `done` whose XLSX sha256 equals its receipt;
   `build-prepared.py` read every `*.xlsx` in a directory, which on a live capture includes
   in-progress and split-parent exports.
2. Dedupe output goes to `<work-dir>/dedupe/`, not `<capture-root>/dedupe/` (capture is read-only).
   Same rules. The dedupe result is now applied: rows whose A/P # is a published permit number are
   not built (the vendored scripts produced `kept_ap_numbers.txt` but `build-prepared.py` never
   read it). Within-capture duplicates: first window in `state.json` key (date) order wins, as in
   `sa_dedupe.py` (`build-prepared.py` used file-name order); 0 duplicates on the trial.
3. Published records come from local files (`lib/published_local.py`) instead of IPFS per account:
   parcel/address from `published-seeds.jsonl`, property from `county_property.parquet` with the
   `published_records.py entity()` null rule, joined on property_cid. Checked against the replay
   fixture: property, parcel and address are equal to the IPFS blocks of 1109099.
4. Linking is done while streaming rows (linked rows kept as JSON text) to bound memory; rules
   unchanged. Unparseable `Iss. Date` is counted as `out_of_scope_no_issue_date` instead of crashing.
5. ZIP entries get a fixed timestamp (1980-01-01) so reruns are byte-identical; written `.tmp` +
   `os.replace`; ZIPs not in the current build are removed. Entry contents unchanged.
6. Detail pages are used only when their `.receipt.json` exists and its sha256 matches.
7. `build-report.json` keeps the vendored counters under `report` plus a `summary`; the unlinked
   list moved to `unlinked.jsonl` (too large for one JSON on the full capture).

`convert_one` (replaces the per-ZIP loop of `scripts/run-transform.sh`): `--offline`, Seed CID
from `seed-cid.txt`/`BEXAR_SEED_CID` instead of a manifest fetch per run, private temp dir +
rename, then `common/permit_rid.py` (README step after transform).
