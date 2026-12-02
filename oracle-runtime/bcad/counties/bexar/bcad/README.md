# Bexar County, TX — BCAD (Harris Govern HGO) transform

County data group for Bexar (FIPS 48029) from the Bexar Appraisal District's HGO public
portal JSON API. It fills the published GIS-derived `TX/bexar/county` group: property,
lot, structure, layouts, owners with mailing addresses, sales history from the deed
history, and tax per year 2021–2026. `parcel_identifier` is the BCAD Property ID.

- Runtime: Elephant CLI 2 (`elephant-cli 2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`),
  scripts mode. No Node or npm needed to run it; Node only runs the test.
- Findings, coverage and gaps: [`docs/bexar-bcad-county-findings.md`](./docs/bexar-bcad-county-findings.md).

## Inputs

Per account, a prepare ZIP with `<id>.json` and the seed records `parcel.json` and
`address.json`. The full capture writes seeds from the BCAD account list, with the export
request as provenance. For accounts already in Atlas, swap in the **published** seed
records (GIS layer request as provenance) before `transform`: kept byte-identical, they make
`hash` derive the property CID Atlas already carries.

## Capture (`scripts/capture.py`, `scripts/start-capture.sh`)

HGO answers HTTP 500 for a year an account did not exist and 204 for a retired id, and
`elephant-cli prepare` aborts a parcel on any non-2xx. So per account:

1. probe flow: detail for the current year (2026; 2027 for an account with no 2026 roll) and
   the deed history;
2. rest flow: detail for the other 2021–2026 years in the probe's `RollHistory`.

The probe's responses are reused, so a full-history account costs 7 calls (was 9). Modes:
- `capture.py pilot <seed.csv> <props> <out> <cli>`: published seeds;
- `capture.py full <accounts.csv> <out> <cli> --workers 32`: account-list seeds, resumable,
  shared back-off, `progress.json`.

`start-capture.sh` starts or resumes the full run. Run notes and the account-list
reconciliation are in [`docs/full-run.md`](./docs/full-run.md). `scripts/account_list.py`
builds the account list.

Readiness: every detail response has `PropertyId` = requested id, `Values.Year` = requested
year and a non-empty `RollHistory`; `deeds` is a list.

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
