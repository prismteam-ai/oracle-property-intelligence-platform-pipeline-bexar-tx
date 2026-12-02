# Bexar County, TX — BCAD (Harris Govern HGO) transform

County data group for Bexar (FIPS 48029) from the Bexar Appraisal District's HGO public
portal JSON API. It fills the published GIS-derived `TX/bexar/county` group: property,
lot, structure, layouts, owners with mailing addresses, sales history from the deed
history, and tax per year 2021–2026. `parcel_identifier` is the BCAD Property ID.

- Runtime: Elephant CLI 2 (`elephant-cli 2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`),
  scripts mode. No Node or npm needed to run it; Node only runs the test.
- Findings, coverage and gaps: [`docs/bexar-bcad-county-findings.md`](./docs/bexar-bcad-county-findings.md).

## Inputs

Per account, one seed ZIP holding the **published** Atlas seed records `parcel.json` and
`address.json` (GIS layer request as provenance). Keeping them byte-identical makes `hash`
derive the same property CID that Atlas already carries.

## Capture (`capture/`, `scripts/capture.py`)

HGO answers HTTP 500 for a year an account did not exist and 204 for a retired id, and
`elephant-cli prepare` aborts a parcel on any non-2xx. So per account:

1. `prepare --multi-request-flow-file capture/probe-2026.flow.json` (detail 2026 + deed
   history); on failure or an empty body, `capture/probe-2027.flow.json` (accounts created
   after the 2026 roll). Neither → retired, no retry.
2. `prepare` with a per-account flow: `detail_<year>` for every year of 2021–2026 the
   account's `RollHistory` lists, plus the current year, plus `deeds`.
   `capture/full-2021-2026.flow.json` is that flow for an account with full history.

Readiness: every detail response has `PropertyId` = requested id, `Values.Year` = requested
year and a non-empty `RollHistory`; `deeds` is a list. Measured safe rate: 32 workers on a
single egress (`docs/bexar-sources.yaml`, appraisal.throughput).

`property-taxing-jurisdiction-and-rate` returns the same per-entity rows as the detail's
`TaxingJurisdictions` (759/759 rows identical on the samples, `scripts/rate_vs_detail.py`).
The transform does not read it; leave it out of a full run (saves 6 calls per account).

## Transform

```bash
cli=/path/to/elephant-cli-2/elephant-cli
zip -qj scripts.zip transforms/{ownerMapping,structureMapping,layoutMapping,utilityMapping,data_extractor}.js
$cli transform --input-zip <account>.zip --scripts-zip scripts.zip --output-zip <account>-out.zip
$cli validate <samples-dir> --output-csv errors.csv
```

All mapping lives in `transforms/data_extractor.js` (one parse of `input.json`); the other
four scripts are required stubs. The CLI's scripts-mode root builder writes
`property_has_address|lot|layout|sales_history|tax`; the script writes the rest.
`scripts/run_all.sh` transforms and validates a directory of prepared ZIPs.

## Checks

- `node --test transforms/data_extractor.test.js` — replays `fixtures/bexar-bcad-replay/`.
  (`scripts/run-transform-tests.mjs` globs `counties/*/transforms/`, one level above this
  track; run the test directly until the runner covers nested tracks.)
- `scripts/coverage_diff.py <prepared> <samples> coverage.json` — field-inventory diff.
- `scripts/code_inventory.py <prepared>` — unmapped-code inventory.
