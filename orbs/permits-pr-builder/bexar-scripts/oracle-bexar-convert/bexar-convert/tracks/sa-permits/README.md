# sa-permits track adapter (San Antonio Legacy Permit Data Portal, issued 1998-01-01..2020-11-29)

Wraps the vendored pipeline in `../../vendor/oracle-bexar/sa-permits` (read-only) for the parallel
runner. Every difference from the vendored code is listed in [CHANGES.md](./CHANGES.md).

## Commands

```bash
T=~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits
nice -n 15 $T/build ~/bexar-data/sa-permits <work-dir>          # one JSON summary line on stdout
$T/convert_one <work-dir>/prepared/<prop_id>.zip <props>/<prop_id>   # exit 0, or 1 + one stderr line
~/bexar-data/bin/elephant-cli validate <props> --output-csv errors.csv
```

- `build` runs on `~/bexar-data/venv/bin/python3 -I` (pyarrow). Single process, ~2.1 GB peak RSS
  and ~150 s for 512k rows on the trial (fixed cost is the situs index; per-row cost is small).
- `convert_one` env: `ELEPHANT_CLI` (default `~/bexar-data/bin/elephant-cli`), `BEXAR_SEED_CID`
  (default `seed-cid.txt`, the live manifest `Seed.ipfsCid`
  `bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu`), `PYTHON`
  (default `~/bexar-data/venv/bin/python3`). Transform is `--offline` (schemas from
  `~/.elephant-cli/schema-cache`). Temp files live in `mktemp -d <props>/.convert-<pid>.XXXXXX`
  and the finished dir replaces `<props>/<pid>` with one `mv`, so 8+ parallel calls are safe.
  The handler package `transform-v2.zip` is (re)built atomically from the vendored
  `transform/handler.js` when missing or older.
- Build inputs override env: `BEXAR_ATLAS_DIR` (default `~/bexar-data/atlas/permits`),
  `BEXAR_SEEDS` (`~/bexar-data/converted/_work/published-seeds.jsonl`), `BEXAR_LEXICON_DIR`
  (`~/bexar-data/converted/_work/lexicon`).

## Finished capture

`~/bexar-data/sa-permits/progress.json` has `"complete": true` (written by `full_capture.py` when
no window is pending, retry or running). Also check `"failed": 0` — a window that failed 5 times
does not block `complete`. `run.sh` then runs `sa_dedupe.py` and logs `dedupe exit 0` to `run.log`
(this adapter does not use that output; it reruns the same rules inside the work dir).
`build` copies the flag into `build-report.json` `summary.capture_complete` (true only when
`complete` is true and `state.json` has no pending/retry/running windows).

## What build reads

- `state.json` (`windows.<start>_<end>.status == "done"` only; split parents, running, pending,
  retry and failed windows are ignored), each done window's `raw/export/issued_*.xlsx` whose
  sha256 equals `raw/export/issued_*.xlsx.receipt.json`.
- `accela/*.csv` (lists Accela copies of Legacy permits, informational; Accela is not ingested).
- `raw/detail/<A/P#>.html` only with a matching `.receipt.json` (none exist: the full capture is
  exports only).
- Read-only: `pi_property_improvement.parquet` (published-permit dedupe), `county_address`,
  `county_address_has_parcel`, `county_parcel` (situs via `common/atlas_index.py`),
  `county_property.parquet` + `published-seeds.jsonl` + `lexicon/class__property.json`
  (published Seed and property records).

## What build writes (`<work-dir>` only)

`prepared/<prop_id>.zip` (`.tmp` + rename; stale ZIPs from an earlier run are removed; fixed ZIP
timestamps so reruns are byte-identical), `build-report.json` (`summary`, `report` counters,
`dedupe`, windows used, `built`), `unlinked.jsonl` (one line per unlinked permit with reason and
candidates), `situs.tsv`, `dedupe/{report.json,kept_ap_numbers.txt,dropped.jsonl,accela_copies_to_drop.json}`.

## Trial (2026-11-26, capture ~24% done: 298 of 1,253 windows, 1998-2003)

512,165 rows; 0 within-capture duplicates; 0 published-number drops (no post-2020 window yet);
0 out of scope; linked 237,604 (213,753 street+zip, 23,851 street-unique-no-zip); ambiguous 6,500;
unmatched 225,640 + 42,421 without a street number; 50,638 linked properties, 434 of them without
a published seed/property (1,988 permits); 50,204 prepared ZIPs holding 235,616 permits.
50 ZIPs converted, `validate`: 50/50 succeeded, 0 errors. Replay fixture `replay-1109099`:
vendored `handler.test.js` passes; through `convert_one` the output equals `expected-output.json`
except `property_improvement_1.request_identifier` = `1632930` (the permit_rid step).

## Blockers / caveats

- Exact-address linking only (vendored rules): ~46% of rows link; the rest stay unlinked.
- No detail pages in the full capture, so every permit is export-only (fewer mapped fields).
- Rows issued 2020-11-30..2021-12-31 are dropped as out of scope (vendored boundary).
