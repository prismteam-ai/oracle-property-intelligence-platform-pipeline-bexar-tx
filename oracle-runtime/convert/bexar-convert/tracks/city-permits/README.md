# city-permits track adapter (Converse, Universal City SmartGov; Leon Valley; Balcones Heights; SWQ)

Wraps the vendored pipeline in `../../vendor/oracle-bexar/city-permits` (read-only) for the
parallel runner. Every difference from the vendored code is in [CHANGES.md](./CHANGES.md).

## Commands

```bash
T=~/code/oracle-bexar-convert/bexar-convert/tracks/city-permits
nice -n 15 $T/build ~/bexar-data/city-permits <work-dir>          # one JSON summary line on stdout
$T/convert_one <work-dir>/prepared/<prop_id>.zip <props>/<prop_id>   # exit 0, or 1 + one stderr line
~/bexar-data/bin/elephant-cli validate <props> --output-csv errors.csv
```

- `build` runs on `~/bexar-data/permits-venv/bin/python -I` (pdfplumber 0.11.8 + pyarrow 21; Leon
  Valley needs pdfplumber). Single process; trial: 80 s, 2.4 GB peak RSS (Atlas situs index +
  59 PDFs).
- `convert_one`: two offline `elephant-cli transform` runs (`transform/handler.js` as
  "Property Improvement", `transform/seed-handler.js` as Seed), unzipped flat into the property
  dir as `run-samples.sh` does, then `common/permit_rid.py`. Env `ELEPHANT_CLI`, `BEXAR_SEED_CID`
  (default `seed-cid.txt` = live manifest Seed CID; also checked against the Seed root the CLI
  writes), `PYTHON`. Private `mktemp -d <props>/.convert-<pid>.XXXXXX`, one `mv` at the end;
  safe 8-way parallel (tested). Packages `pi.zip`/`seed.zip` are rebuilt atomically from the
  vendored handlers when missing or older. A parcel whose permits are all out of scope exits 1
  with `no property_improvement written (all permits out of scope)`; `build` already skips
  those, so this should not occur.
- Build input env overrides as in sa-permits: `BEXAR_ATLAS_DIR`, `BEXAR_SEEDS`, `BEXAR_LEXICON_DIR`.

## Finished capture

`~/bexar-data/city-permits/progress.json` `"complete": true`, equivalently `"phase": "complete"`
(set by `full_capture.py` after static sources, SmartGov enumeration of both cities and the 4
SmartGov detail rounds). `"failed"` then counts SmartGov GUIDs still not ready after 4 rounds;
`"remaining"` is null until both cities' `smartgov/ids/<city>/done.json` exist. `run.sh` logs
`capture exit 0` to `run.log`. `build` copies the flag into `build-report.json`
`summary.capture_complete`.

## What build reads (completed items only)

- `smartgov/details/<guid>/receipt.json` with `"ready": true` and sha256 of the gunzipped
  `detail.html.gz` equal to the receipt (ready:false / mid-rewrite pages are skipped and counted).
- `leon-valley/*.pdf` with a `*.receipt.json` of `http_status` 200 and matching sha256; the
  record's `source_http_request.url` is the receipt's URL.
- `cloudpermit/search-applications-skip*.json` and `swq/swq-*.json` pages with 200 receipts and
  matching sha256 (Cloudpermit dedupe by record id across pages; a short total is an extract error).
- Read-only Atlas tables `county_address`, `county_address_has_parcel`, `county_parcel` (linking,
  vendored `link_bcad.py --atlas-tables`), `county_property.parquet` + `published-seeds.jsonl`
  (published Seed and property records).

## What build writes (`<work-dir>` only)

`records.jsonl`, `link/{linked,unlinked,lookups}.jsonl`, `prepared/<prop_id>.zip` (`.tmp` +
rename, fixed ZIP timestamps, stale ZIPs removed), `build-report.json` (`summary`,
`extract_stats`, `extract_errors`, `link_by_source`, skipped lists, `built`).

## Trial (2026-11-26, capture phase `smartgov-enumeration`)

9,920 records: Leon Valley 6,651 (59/59 PDFs, 0 parse errors), SWQ 3,231, Cloudpermit 37 (37/37),
SmartGov 1 (Converse; 74 detail receipts still `ready: false`). Linked 3,821 (LV 3,785,
Cloudpermit 35, SmartGov 1); ambiguous 277 (LV); unmatched 2,596 (LV 2,425 no BCAD match + 164
unparseable address; Cloudpermit 2 prop_id not in BCAD; SWQ 5 without geometry); SWQ 3,226
unlinked by operator default. 1,328 linked parcels: 10 not in the published county group, 156
with only out-of-scope (EXCLUDE) Leon Valley types (794 out-of-scope permits in total), 1,162
prepared ZIPs holding 3,522 permits. 50 converted (every non-LV ZIP + an LV spread):
`validate` 50/50, 0 errors. Parcel/address/property in the ZIPs equal the vendored
`build_inputs.py` output from the county tables (193/193 compared).

## Blockers / caveats

- SmartGov (Converse, Universal City) details are not yet captured: enumeration is running
  (5,390 GUIDs known) and the detail round so far yields `ready: false` (HTTP null/405). Universal
  City has no records yet. Rerun `build` when `complete` is true.
- SWQ is never linked (operator default), so it produces no ZIPs.
- Leon Valley links by exact situs only: 57% of its rows link.
