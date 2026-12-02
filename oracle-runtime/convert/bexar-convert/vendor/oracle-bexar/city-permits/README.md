# Bexar County, TX — suburban city permits transform (Property Improvement)

Turns the harvestable suburban permit sources of Bexar County into the published
`TX/bexar/property_improvement` shape: per BCAD parcel, a Seed root (`parcel`,
`address`, `address_has_parcel`) and a Property Improvement root
(`property` → `property_improvement_N` via `property_has_property_improvement`).

| Source | Jurisdiction | Capture | Link key printed by the source |
|---|---|---|---|
| Granicus SmartGov | Converse | `capture/smartgov-capture.mjs` (approved browser profile) | Geo ID (BCAD `AcctNumb`) |
| Granicus SmartGov | Universal City (Bexar parcels only) | same | BCAD Property ID |
| MGO "Permit Totals" monthly PDFs | Leon Valley | `capture/fetch-static.sh … leon-valley` | site address only |
| Cloudpermit public records | Balcones Heights | `capture/fetch-static.sh … cloudpermit` | BCAD Property ID |
| County PW `SWQ_Permits` layer | Unincorporated Bexar | `capture/fetch-static.sh … swq` | point geometry |

## Runtime and commands

- Elephant CLI 2 (`elephant-cli 2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`)
  for `transform` and `validate`, against `https://lexicon.elephant.xyz/api/manifest`.
- Python 3.9+ with `pdfplumber` and `pyarrow` (run with `python3 -I`); Node 22 for the
  SmartGov capture (Playwright + `chrome-headless-shell`) and the handler tests.

```bash
# 1. capture (samples only; full runs follow the measured rates in bexar-sources.yaml)
PLAYWRIGHT_DIR=<dir with node_modules/playwright> HS=<chrome-headless-shell> \
  node capture/smartgov-capture.mjs <smartgov-seed.csv> <root>/samples/smartgov [guid …]
capture/fetch-static.sh <root>/samples cloudpermit
capture/fetch-static.sh <root>/samples swq
capture/fetch-static.sh <root>/samples leon-valley <leon-valley-seed.csv>

# 2-5. extract -> link -> build inputs -> CLI 2 transform (two groups) -> validate
ELEPHANT_CLI=<elephant-cli 2> PYTHON=<python with pdfplumber+pyarrow> \
LEON_VALLEY_SEED=<leon-valley-seed.csv> SWQ_IDS=<objectids or empty for all> \
  ./run-samples.sh <root> <county-tables-dir> [leon-valley-rows-per-pdf, 0 = all]

# 6. coverage proof and tests
python3 -I coverage/field_inventory.py --root <root> --out <root>/work/coverage.json
node --test transform/handler.test.mjs
```

`<county-tables-dir>` holds the `parcel`, `address`, `address_has_parcel` and `property`
Parquet tables exported from the published TX/bexar county CAR (`elephant-cli
export-tables`). The seed and property records are reused byte for byte so every permit
property keeps the published property CID.

## Stages

1. `extract/extract_records.py` — one raw record per permit, labels as printed. Applicant
   e-mail and phone (Leon Valley), owner-of-record names (SmartGov contacts) and the SWQ
   owner mailing address are personal data: they are withheld at extraction and never
   reach any output.
2. `link/link_bcad.py` — BCAD Property ID from the county GIS parcel layer, verified
   against the printed situs; unresolved records go to `unlinked.jsonl` with a reason.
3. `prepare/build_inputs.py` — one CLI 2 input ZIP per parcel.
4. `transform/handler.js` (Property Improvement) and `transform/seed-handler.js` (Seed),
   run by `elephant-cli transform --transform-zip … --data-group …`.

See `docs/bexar-city-permits-findings.md` for the sample list, coverage result, lexicon
gaps and open decisions.

## Linking against the published county tables (no map queries)

`link/link_bcad.py --atlas-tables <dir>` matches against a local, read-only copy of the published
Atlas `TX/bexar/county` tables (`county_address`, `county_address_has_parcel`, `county_parcel`
Parquet, fetched by part CID; `../common/atlas_index.py`). It makes no GIS request. The rules are
unchanged except: the published tables carry no Geo ID, so Converse links by the exact situs rule
(the printed Geo ID stays in the record as evidence), and SWQ records are never linked (operator
default 2026-11-26). On the pilot-2 records the linked set and every Property ID were identical
to the GIS linker (150/150), in 7 s instead of 274 s.

## Full capture

`capture/full_capture.py --root ~/bexar-data/city-permits --workers 4` (env `PLAYWRIGHT_DIR`, `HS`):
Cloudpermit (paged by total-count), SWQ (paged by resultOffset), every Leon Valley report PDF on
the city's index pages (plus `leon-valley/known-urls.txt`), SmartGov enumeration
(`capture/smartgov-enumerate.mjs`, one session per city) and SmartGov details at 4 workers.
Resumable; writes `progress.json` every minute and backs off on refusals, errors and not-ready pages.
After a capture, `request_identifier` is set to the permit number by
`../common/permit_rid.py <props-dir>` before validate/hash (operator default).
