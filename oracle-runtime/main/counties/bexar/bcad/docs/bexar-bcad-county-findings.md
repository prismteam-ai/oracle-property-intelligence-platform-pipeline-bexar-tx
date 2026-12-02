# Bexar County, TX — BCAD transform findings (2026-11-26)

- Source: BCAD Harris Govern HGO public portal JSON API, `https://hgo.harrisgovern.com/bexar/api/property/property-details/`
  (`property-detail-data?PropertyId=&Year=`, `property-deed-history?propertyId=`,
  `property-taxing-jurisdiction-and-rate?PropertyId=&Year=`). Plain HTTPS, no challenge,
  no account, no terms accepted. Egress: operator-approved US VPN, Houston TX (AS212238).
- CLI: Elephant CLI 2, `elephant-cli 2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`,
  used for `prepare`, `transform`, `validate`, `hash` (packed default), CAR `validate` and `export-tables`.
- Lexicon: live manifest `https://lexicon.elephant.xyz/api/manifest`; County data group
  `bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq`, Seed `bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu`.
- Data group: **County**. The standalone `Sales_History` and `Tax` groups require
  `property_has_file`/`tax_has_file` document records the source does not have; the
  published Bexar county group already carries `sales_history` and `tax` inside County.

## Samples (20 accounts: 19 transformed, 1 retired)

Chosen by variability from the pilot seed list, the 24-account tax comparison set and
2,600 saved details. Seed records are the published Atlas seed rows.

| BCAD Property ID | case | state code | years captured | property_type / usage | sales | tax years | paths: extracted / gap / excluded |
|---|---|---|---|---|---|---|---|
| 348368 | normal-A1 | A1 | 2021-2026 | SingleFamily / Residential | 7 | 6 | 51 / 86 / 50 of 187 |
| 733934 | homestead-HS | A1 | 2021-2026 | SingleFamily / Residential | 2 | 6 | 49 / 83 / 45 of 177 |
| 660971 | over65-freeze | A1 | 2021-2026 | SingleFamily / Residential | 4 | 6 | 51 / 102 / 50 of 203 |
| 686159 | disabled-vet-DV4-OV65 | A1 | 2021-2026 | SingleFamily / Residential | 7 | 6 | 51 / 87 / 50 of 188 |
| 313057 | disabled-DP | A1 | 2021-2026 | SingleFamily / Residential | 2 | 6 | 51 / 84 / 50 of 185 |
| 105215 | exempt-EX-XV (church) | A1 | 2021-2026 | SingleFamily / Residential | 1 | 6 | 49 / 95 / 50 of 194 |
| 742014 | exempt-EX-XV (city ROW) | C1 | 2021-2026 | VacantLand / Residential | 1 | 6 | 39 / 64 / 41 of 144 |
| 1413859 | fourplex | B1 | 2024-2026 | MultipleFamily / Residential | 2 | 3 | 44 / 94 / 42 of 180 |
| 122010 | exempt senior apartments, 4 buildings | B2 | 2021-2026 | MultipleFamily / Residential | 3 | 6 | 50 / 89 / 50 of 189 |
| 1450500 | builder inventory, 9 entities | O1 | 2026 | VacantLand / Residential | 0 | 1 | 30 / 59 / 35 of 124 |
| 612402 | vacant lot | C1 | 2021-2026 | VacantLand / Residential | 2 | 6 | 38 / 71 / 44 of 153 |
| 387208 | vacant lot with unit number | C1 | 2021-2026 | VacantLand / Residential | 2 | 6 | 38 / 67 / 39 of 144 |
| 483708 | commercial garage | F1 | 2021-2026 | Building / AutoSalesRepair | 4 | 6 | 48 / 100 / 48 of 196 |
| 452167 | industrial, 7 improvements | F2 | 2021-2026 | Building / Industrial | 2 | 6 | 49 / 109 / 43 of 201 |
| 250913 | rural homestead with ag land | E1 | 2021-2026 | SingleFamily / Residential | 2 | 6 | 50 / 86 / 45 of 181 |
| 1314505 | ag land with sheds | D2 | 2021-2026 | LandParcel / Agricultural | 2 | 6 | 48 / 90 / 48 of 186 |
| 341955 | mobile home on owned land | A2 | 2021-2026 | MobileHome / Residential | 4 | 6 | 51 / 93 / 50 of 194 |
| 1462199 | 2027-only (Year=2027 fallback) | O1 | 2027 | VacantLand / Residential | 0 | 0 | 17 / 30 / 26 of 73 |
| 1462554 | 2027-only (Year=2027 fallback) | O1 | 2027 | VacantLand / Residential | 0 | 0 | 16 / 22 / 21 of 59 |
| 471009 | retired id | - | none (HTTP 204 for 2026 and 2027) | not transformed | - | - | - |

"paths" counts distinct non-empty source leaf paths across all captured responses of the
account (`scripts/coverage_diff.py`). No class (a) or class (b) gap remains: every path is
extracted with its value checked in the output, a class (c) lexicon gap, or a documented
exclusion. Captures: 188 KB for 19 accounts, 1 worker, about 20 s per account.

## Results

- `elephant-cli validate` over the 19 samples: **0 error rows**, 19/19 succeeded.
- `hash` (packed): 97 blocks, CAR root `baguqeerahmxjcpnuy2e5mr3n53itgrxia5yibatarc4biseszqcfuvgcwjsq`;
  `validate sample-county.car`: graph 0, lexicon 0, orphans 0, "CAR passed every check".
- **Property CID = published Atlas property CID for 19/19** (seed records kept identical).
- `export-tables`: 29 tables, 29 parts (root `baguqeeratdcicv7wkfmgwgumc2timxu27dxrvkpgcsucs6pkjr34y5hgikaa`); every
  emitted class and relationship has its own table. Rows equal transformed files, except
  `sales_history` 45 of 47: two identical same-day records of 122010 share one CID.
- Yearly tax: Σ per entity of `round(taxable_val × tax_rate / 100, 2)`, capped at
  `freeze_ceiling` where `use_freeze = T`. Equal to the speed probe's validated computation
  on 58/58 overlapping account-years (56 exact, 2 within $0.01 — half-up vs float rounding).
  Differences from the Tax Office levy are the known ones: storm-water fee ($22.22), ISDs
  the Tax Office does not collect (1450500), adjusted OV65 freeze ceilings.
- Fill on samples: sales_history 47 (date 39; the 8 undated rows are BCAD's oldest
  entries), `sale_type` 1 (substitute trustee's deed), deed_type 17/47, instrument 28/47;
  tax 94 (yearly tax and taxable value 94/94); 659 per-jurisdiction lines (exemption type
  37, exemption amount > 0 on 406).
- `node --test …/data_extractor.test.js`: 5/5 pass on `fixtures/bexar-bcad-replay/` (348368).

## Mapping summary

| lexicon | from |
|---|---|
| property | detail (2026, else 2027): legal description, state code → property_type, use code/roll → usage, build_status, structure_form (A1/A2), main-area year built, subdivision from the abstract code name, zoning, historic subset |
| lot | land segments: area, acres, lot_type by acreage, frontage/depth (single segment only), paving (asphalt/concrete details) |
| structure | main improvement: stories, number of buildings, living area 1st floor / upper floors |
| layout | one Building per improvement with a main area (livable, total area, year) + child spaces (living area by floor, garage, carport, porch, patio, terrace, deck, pool, spa, shed) |
| person / company + mailing_address | current owner of record (joint owners split, continuation line, confidential owners skipped) |
| sales_history + deed | each deed-history row: transfer date, deed type, book, page, instrument; grantee → `sales_history_has_person|company`; no price (Tex. Tax Code §22.27, Gov't Code §552.149) |
| tax (per year) | that year's detail: market, assessed, land, improvement, HS cap loss, ag use value, county/city/school/college/hospital taxable, exemption amount, millage (Σ rate × 10), yearly tax, calendar-year period |
| tax_jurisdiction + tax_exemption | each levying entity (rate > 0); one line per year and entity: rate, taxable, exemption amount, exemption type when exactly one mapped code applies |

## Lexicon gaps (class c) and modelling limits

No lexicon class accepts `source_payload`, so these values are not carried in the output.

- **Not expressible in CLI 2 scripts mode:** `property_has_parcel`, `person_has_property`,
  `company_has_property`. The scripts-mode root builder only writes its own key list and
  overwrites a script-written County root. The current owner remains reachable through
  its mailing address and as grantee of the latest deed. A handler package
  (`writeRelationship`) could write these edges but needs a `captures.json` input, which
  multi-request `prepare` does not produce.
- **Grantor:** no seller-role edge in the County group (28/47 deed rows carry a grantor).
- **Sale type:** only foreclosure/probate deed types map; warranty, special warranty,
  quitclaim and generic "Deed" rows say nothing about the sale circumstance.
- **Deed type:** generic `Deed` (28), `ML` marriage license, `DC` death certificate have no `deed_type`.
- **Exemption type:** HS → Homestead, OV65 → Senior, DP/DV* → Wid/Vet/Dis. EX-XV (total
  exemption) has no enum value; lines with two mapped types (HS + OV65) keep a null type
  because BCAD gives the exemption amount per entity, not per exemption.
- **Structured situs:** the property address is the published seed address (unnormalized);
  BCAD's street number/prefix/name/unit, block and lot are not written so the property CID
  stays equal to Atlas.
- **No field:** Geographic ID / Tax Office account, DBA name, tax agent, ARB protests,
  appraiser comment, account creation date, neighborhood/region/map/submarket codes,
  appraisal method, appraised value, circuit-breaker and timber values, per-improvement and
  per-land-segment values, construction class, ownership percentage, exemption
  qualification year, freeze year. Material subclass codes combine materials
  (Brick/Stone/Wood, Alum/Vinyl) and do not map to one exterior-wall enum value.
- **Withheld:** owner and agent phone numbers (no County-group home; personal data).
- **Prior-year owners:** each year's detail names that year's owner; only the current owner
  is written, ownership history comes from the deed history.
- **2027 roll:** for 2027-only accounts the property facts come from Year=2027; their tax is
  out of the 2021–2026 scope (2027 values are not certified).

## Unmapped-code inventory (samples)

- deed types without `deed_type`: `Deed` 28, `ML` 1, `DC` 1 (mapped: SWD 6, GWD 5, WD 4, STD 1, QC 1)
- exemption codes without `exemption_type`: `EX-XV`
- improvement detail codes without a layout space type: `150` retirement home, `320`
  warehouse, `350` service garage, `400` office (main areas of commercial buildings, kept on
  the Building layout), `FEN` fence, `CNP`/`CAN` canopy, `ENC` enclosure, `ASP`/`CON` (lot paving)
- taxing entities: all mapped (County, Municipal, ISD, college, hospital, river authority →
  Water District, emergency districts → Fire District, TIF/TIRZ/PID → Improvement District)
- state codes seen: A1, A2, B1, B2, C1, D1/D2, E1, F1, F2, O1; J, X and others fall back to
  Building/VacantLand with a warning

## Before a full run

- Seed: the published GIS seed covers 723,651 accounts; the ~28.6k BCAD accounts without
  geometry need seed rows from the BCAD account list (`docs/bexar-sources.yaml`, parcel).
- Calls per account: 1–2 probe + (years + 1) — about 8, minus the probe repeat if the
  wrapper merges the probe into the full flow. Drop `property-taxing-jurisdiction-and-rate`.
- `elephant-cli prepare` runs a flow's requests one after another (~1.8 s per call here);
  throughput comes from parallel accounts, capped at the measured 32 workers.
- Name parsing is heuristic: two given names after "&" are read as sharing the first
  owner's surname. Review a larger sample of joint-owner strings before scaling.
