# Bexar County, TX — San Antonio Legacy permits (track `sa-permits`)

City of San Antonio Legacy Permit Data Portal (`legacypermitdataportal.sanantonio.gov`, Hansen
data) → `Property Improvement` records for permits **issued 1998-01-01..2020-11-29**, the span
before the published `TX/bexar/property_improvement` group (data.sanantonio.gov, from
2020-11-30). Findings and coverage proof: [`docs/findings.md`](./docs/findings.md).

## Runtime and inputs

- Capture: `scripts/lpdp-capture.mjs` (Node 22 + Playwright Chromium headless shell, approved
  profile of `use-oracle/reference/source-access.md` §3). The portal is Blazor Server with no
  bot challenge; Elephant CLI `prepare` cannot drive its SignalR UI, so capture is custom.
  - `export "MM/DD/YYYY - MM/DD/YYYY"`: issued-date window → Export XLSX + receipt.
  - `detail <A/P#>`: A/P # search → detail view, every tab's container (values frozen into the
    HTML) + gzipped full page + receipt.
- Published records: `scripts/fetch-published.py` pulls the exact Seed entities and County
  `property` record of each BCAD account from IPFS (CIDs from the Atlas county tables).
- Build: `scripts/build-prepared.py` dedupes rows, applies the scope boundary, links each permit
  to one BCAD Property ID by exact address (see the rules in its docstring), writes one Transform
  v2 prepared ZIP per property and `build-report.json` (linked, ambiguous, unmatched, out of
  scope). Unlinked permits are reported and never transformed.
- Transform: `transform/handler.js` (Transform v2 handler) run by **Elephant CLI 2** through
  `scripts/run-transform.sh <prepared-dir> <out-dir>` (`ELEPHANT_CLI` = the binary). It also adds
  the exact Seed group, so `<out>/props/<prop_id>/` is ready for `elephant-cli validate`.
- Coverage: `scripts/coverage.py <prepared-dir> <out>/props field-map.json` — field-inventory
  diff with an independent parser (`scripts/raw_inventory.py`); fails on any unclassified field.
- Replay: `fixtures/replay-1109099/` + `transform/handler.test.js`
  (`ELEPHANT_CLI=… node --test counties/bexar/sa-permits/transform/handler.test.js`). The
  runtime's `test:transforms` glob (`counties/*/transforms/*.test.js`) does not reach this
  nested track directory; run it directly.

```bash
OUT=/tmp/bexar-transform-sa-permits
node scripts/lpdp-capture.mjs export "06/01/2010 - 06/01/2010"          # OUT env sets the capture dir
node scripts/lpdp-capture.mjs detail 1632930
python3 -I scripts/fetch-published.py sample_properties.tsv $OUT/work/published
python3 -I scripts/build-prepared.py --exports $OUT/samples/raw/export --details $OUT/samples/raw/detail \
  --published $OUT/work/published/published.json --situs bcad_situs.tsv --out $OUT/work/prepared
ELEPHANT_CLI=/path/to/elephant-cli scripts/run-transform.sh $OUT/work/prepared $OUT/work/out
elephant-cli validate $OUT/work/out/props --output-csv errors.csv
python3 -I scripts/coverage.py $OUT/work/prepared $OUT/work/out/props field-map.json
```

Captures, prepared ZIPs and outputs stay outside Git (`/tmp/bexar-transform-sa-permits/`).
