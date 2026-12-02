# Bexar stage-1 incremental conversion (local, not committed)

Converts captured Bexar data while the captures run. Elephant CLI 2 build 94db3af
(`~/bexar-data/bin/elephant-cli`, sha256 b02756b6…). Nothing here hashes, uploads or publishes.

## Run
```bash
cd ~/code/oracle-bexar-convert/bexar-convert
python3 -I vendor/bcad/scripts/run_detached.py ~/bexar-data/converted/runner.out \
  nice -n 15 caffeinate -i python3 -I runner/convert.py run --workers 4 --batch 100 --exit-when-done
```
Stop: `kill <pid in ~/bexar-data/converted/runner.lock>` (SIGTERM; in-flight batches are redone on restart).
Resume: same command. Progress: `~/bexar-data/converted/progress.json` (every 60 s). Log: `runner.log`.

## Layout
- `vendor/` read-only copies of the source converters (tax-office, bcad, merge, oracle-bexar permits/clerk/common).
- `transforms/tax-office/` Tax Office extractor: writes only 2003–2020 `tax_<year>` + seed (no property).
- `transforms/bcad/` BCAD scripts with one fix (see `CHANGES.md`: `/` designations out of `middle_name`).
- `tracks/{sa-permits,city-permits}/` build + convert_one adapters (see their README/CHANGES).
- `runner/build_published_db.py` published seed + stand-in property index (`_work/published.sqlite`).
- `runner/convert.py` the runner; `runner/bench.py` the worker-count benchmark.

## Data decisions
- Published seeds: `~/bexar-data/converted/_work/published-seeds.jsonl` (709,970; built with
  `vendor/merge/published_records.py seeds` from `~/bexar-data/atlas/permits/county_*.parquet`).
  89 seeds whose published address is `{"unnormalized_address": null}` were rebuilt wrong by the
  vendored null rule (it drops all address nulls); patched to the published form, CID-verified 89/89.
  Random 500-account sample: 1000/1000 seed records reproduce the published CIDs.
- Tax Office output = `tax_<year>.json`, `relationship_property_tax_<year>.json` (from `./property.json`,
  i.e. BCAD's property at merge), Seed group. Validated with a stand-in property (published County
  property, or BCAD's converted property for BCAD-only accounts), removed after validation.
- Output: one ZIP per property (`data/*.json`) under `~/bexar-data/converted/<track>/props/`.

## Lexicon outages (2026-11-26 change)
- `transform --offline` reads only `<schema-cache>/manifest.json` (it fetches nothing). The runner
  gives it a private pinned cache `~/bexar-data/converted/_work/schema-cache-pinned/` (manifest
  sha256 `7084b933…` checked at start; all 159 manifest schemas present, each CID-verified;
  read-only files). It no longer shares the cache other CLI runs rewrite.
- `validate` stays online (live manifest), with a per-worker cache under `_work/schema-cache-live/`.
- A lexicon network failure (manifest/schema fetch 5xx, EOF, refused, timeout) in transform or
  validate requeues the whole batch, with one shared backoff of 30 s doubling to 600 s that
  resets on the next good batch. It is never counted as an error or toward the 0.1 % halt.
  `progress.json` → `lexicon_retries`.
- The 59 Tax Office items hit by the 13:0x outage were removed from the ledger and requeued;
  their error lines are kept in `tax-office/errors-network-requeued.jsonl`.
