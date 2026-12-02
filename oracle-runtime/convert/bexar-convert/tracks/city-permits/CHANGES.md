# Changes relative to vendor/oracle-bexar/city-permits (and common/)

Unchanged and used in place: `transform/handler.js`, `transform/seed-handler.js`,
`link/link_bcad.py` (run as a subprocess with `--atlas-tables ~/bexar-data/atlas/permits`, no
per-PDF sampling), every parser in `extract/extract_records.py` (imported), `common/atlas_index.py`,
`common/permit_rid.py`.

1. `lib/extract_full.py` replaces the four `*_records()` iterators of `extract_records.py`, which
   read the sample layout (`search-applications.json`, `swq-all.json`, Leon Valley seed CSV). It
   reads the full-capture layout of `capture/full_capture.py` and only completed items (receipt
   ready/200 + sha256 match). Field mapping, PII withholding and record shape are unchanged.
   Differences: the Leon Valley URL comes from each PDF's receipt (not a seed CSV/default URL);
   Cloudpermit pages are unioned and deduped by id (total-count checked over all pages instead of
   one page); SWQ has no OBJECTID sample filter; a SmartGov page failing its readiness check or a
   PDF failing to parse is recorded in `build-report.json extract_errors` instead of aborting.
2. `build` replaces `prepare/build_inputs.py`: parcel/address from `published-seeds.jsonl`,
   property from `county_property.parquet` with the `published_records.py entity()` null rule
   (vendored `record()` dropped every null; identical on all 193 compared parcels). Same ZIP
   entries, names and JSON formatting; fixed ZIP timestamps, `.tmp` + rename, stale ZIPs removed.
3. Parcels whose linked permits are all Leon Valley types the handler maps to `EXCLUDE` (keys read
   from `transform/handler.js`) get no ZIP and are counted (`run-samples.sh` transformed them and
   skipped the empty output). Mixed parcels keep every record in `permits.json`, as before.
4. `convert_one` = the per-ZIP loop of `run-samples.sh` with `--offline`, no exit-2 retry (offline
   needs no manifest), private temp dir + rename, then `common/permit_rid.py`.
