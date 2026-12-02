# Bexar County, TX — Tax Office (ACT webdev) transform

County data group for Bexar (FIPS 48029) from the Bexar County Tax Assessor-Collector's ACT
webdev site. It adds **Tax for tax years 2003–2020** to the published `TX/bexar/county`
property. BCAD (track `../bcad/`) writes 2021–2026, so this transform writes no 2021+ row;
the Tax Office 2021–2026 levy is used only as a cross-check of BCAD.

- Runtime: Elephant CLI 2 (`elephant-cli 2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`),
  scripts mode. No Node or npm needed to run it; Node only runs the test.
- Findings, coverage and gaps: [`docs/bexar-tax-office-county-findings.md`](./docs/bexar-tax-office-county-findings.md).

## Inputs

Per account, one ZIP with:

- `parcel.json`, `address.json`: the **published** Atlas Seed records, unchanged (property CID).
- `input.json`: `prepare` output (`levy`, `detail`) with each page cut to the ACT content
  block, plus `published_property`, the **published** Atlas County `property` record,
  unchanged. CLI 2 scripts mode stages only `input.json`, `parcel.json` and `address.json`,
  so the property record travels inside `input.json`.

`scripts/seed_from_atlas.py` writes the seed and property files from rows read out of the
published Bexar tables (Atlas page `counties/TX/bexar.json` → `tables` root → `parcel`,
`address`, `property` parts). The seed address is the address row with `country_code`.
`scripts/record_cid.py` checks that the reused records get the published CIDs.

## Capture (`capture/`, `scripts/capture.py`)

CAN = BCAD geo_id without dashes. One multi-request flow per account
(`capture/levy-detail.flow.json`, CAN written literally):

- `levy` `reports/jurisdictiondetail.jsp?can={CAN}&ownerno=0`: one row per year (market
  value, exemption codes, levy, paid, remaining levy, remaining fees, total due), plus a
  per-jurisdiction breakdown for **open-balance years only**.
- `detail` `showdetail2.jsp?can={CAN}`: current year only. The transform reads nothing from
  it. Drop it from a full run, which halves the number of calls.

Readiness, checked on the full page: `Account No.:` followed by the CAN, plus the `Tax Levy`
header. `Invalid account` / `An error has occurred` → NO_ACCOUNT (accounts created after
the 2026 roll; do not retry). Trim: from `<!-- ACT: Start Content -->` to
`<!-- ACT: End Content -->`, plus `<title>`. A missing container is RETRYABLE. The full page
is kept gzipped, with its sha256 in the receipt. Measured safe rate: 4 workers
(`docs/bexar-sources.yaml`, tax.throughput).

## Transform

```bash
cli=/path/to/elephant-cli-2/elephant-cli
zip -qj scripts.zip transforms/{ownerMapping,structureMapping,layoutMapping,utilityMapping,data_extractor}.js
$cli transform --input-zip <account>.zip --scripts-zip scripts.zip --output-zip <account>-out.zip
$cli validate <samples-dir> --output-csv errors.csv
```

`transforms/data_extractor.js` parses the levy page once and writes `tax_<year>` for
2003–2020. The CLI's root builder writes `property_has_tax`, `property_has_address`,
`property_has_parcel` and the Seed group. `scripts/run_all.sh` transforms and validates a
directory.

**Storm-water fee.** The year row's `Tax Levy` includes the Federal Stormwater Fee. The fee
was approved in 2008 and applies only to improved land in unincorporated Bexar, never to
exempt property. Before 2021 the page does not split the fee out, so `yearly_tax_amount` is:

- written for 2003–2007;
- written for 2008–2020 when the levy is 0, or when the printed breakdown shows a city and
  no fee line;
- otherwise `null`. Market value is still written.

## Checks

- `node --test transforms/data_extractor.test.js` replays `fixtures/bexar-tax-office-replay/`
  (250913). `scripts/run-transform-tests.mjs` globs only `counties/*/transforms/`, so run
  this test directly.
- `scripts/inventory.py <inputs> inventory.json` builds the raw field inventory.
  `scripts/coverage_diff.py inventory.json <samples> coverage.json` diffs it against the output.
- `scripts/bcad_crosscheck.py inventory.json <bcad-samples> out.json` compares the 2021–2026
  levy with BCAD and writes no records.
