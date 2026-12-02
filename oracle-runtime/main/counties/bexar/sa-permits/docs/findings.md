# Bexar SA Legacy permits — transform findings (2026-11-26)

## Tooling

- Elephant CLI 2 (experimental) `2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`
  (aarch64-apple-darwin), chosen by the operator. Transform: handler mode, `--data-group
  "Property Improvement"`. `hash`, `export-tables`, upload and Atlas were out of scope for this run.
- Lexicon manifest: `https://lexicon.elephant.xyz/api/manifest` (live; a run with a broken
  manifest URL fails). Property Improvement group `bafkreicyzywzwhmguojpi2otgrwsyi37le3u4lnavljbxu76cnrudxaxfu`,
  Seed `bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu`, class `property_improvement`
  `bafkreid5jnt3qgp4qmb4iea6klbdpprd6evpgrpc3gofseol4s3kdljeam`.
- Egress: operator-approved US VPN (Houston TX, AS212238). Source row of source-access.md §1:
  none — no refusal and no challenge; approved browser profile, 1–2 workers.

## Source and shape

- Portal: Blazor Server + Syncfusion grids. Search by issued-date window → Export XLSX (19
  columns); detail view per A/P # with tabs Building Application, Site/Property, Applicants,
  Inspections, Reviews and one type tab (Residential/Commercial Building, Plumbing, Electrical,
  Mechanical, Fire Systems, Tree, Storage Tanks, Certificate of Occupancy, Misc With/Without Review).
- **No replayable HTTP request exists** per record: results arrive over the SignalR circuit and
  Export is a base64 `data:` URL built in the page. Every `property_improvement` carries
  `source_http_request = {GET https://legacypermitdataportal.sanantonio.gov}` (the lexicon URL
  pattern rejects the bare trailing slash); the receipt beside each capture records the UI
  actions (field + value, clicks), the time, byte count and sha256.
- Output shape matches the published `TX/bexar/property_improvement` group: Seed (parcel,
  address, address_has_parcel) + `property` + `property_improvement` linked by
  `property_has_property_improvement`. Seed and property records are the exact published
  blocks: 51 of 51 compared byte-identical (canonical JSON) with the IPFS blocks of the county
  group, so the property CIDs equal the published ones (to be proved by `hash` in the
  publication stage).
- The Hansen `Parcel` / `Parcel ID` is **not** a BCAD Property ID (1601117: Hansen 604253 at
  8915 HANOVER FOREST; BCAD 604253 is 1934 RIDGE PARK). Linking is by address only.

## Samples

6 export windows captured (receipts under `/tmp/bexar-transform-sa-permits/samples/raw/export`):
issued 1998-01-02 (113 rows), 2005-02-07 (345), 2010-06-01 (284, reused probe capture),
2015-05-11 (260), 2020-11-24 (492), and 2020-11-30..12-01 (141, post-boundary, dedupe check).
2020-11-27 (pilot seed) returned no rows (holiday). 20 detail pages, 0 retries, ~37 s each per
worker with 2 workers.

17 BCAD properties / 24 permits transformed, spanning 1998–2020 and 10 of the 12 Hansen A/P types
(DEMO and the export-only variants of COO/TREEPERM not separately sampled), with multi-permit
properties (687351, 1140527, 1094592, 734144, 644679), an export-only property (644679), a
stop-work permit, an expired permit, child/parent permits, and a certificate of occupancy.
Unlinked controls (captured, not transformed): 1601117 (no BCAD situs at 8915 HANOVER FOREST
78023), 1625860 STORTANKS (9333 SW 410 78073, unmatched), 1625848 (312 PEARL PKWY: 8 BCAD accounts, ambiguous).

| BCAD prop | A/P # | A/P type | issued | export mapped+key / non-empty | detail mapped+duplicate / non-empty | improvement_type | action | status |
|---|---|---|---|---|---|---|---|---|
| 1094592 | 1602189 | PLUMBPERM | 06/01/2010 | 9/12 | 12/145 | Plumbing | New | Completed |
| 1094592 | 1602191 | PLUMBPERM | 06/01/2010 | 9/12 | export only | Plumbing | New | Completed |
| 1109099 | 1632930 | MISCREV | 06/01/2010 | 8/11 | 10/52 | DrivewayPermit | New | Permitted |
| 1117006 | 1631026 | TREEPERM | 06/01/2010 | 8/13 | 12/132 | VegetationRemoval | Remove | None |
| 1140527 | 1608364 | RESBLDGGEN | 06/01/2010 | 12/17 | 16/231 | ResidentialConstruction | New | Completed |
| 1140527 | 1632753 | ELECPERM | 06/01/2010 | 11/15 | export only | Electrical | New | Completed |
| 1140527 | 1632977 | ELECPERM | 06/01/2010 | 11/14 | export only | Electrical | New | Completed |
| 1265783 | 2029315 | RESBLDGGEN | 05/11/2015 | 11/15 | 15/319 | ResidentialConstruction | New | Completed |
| 387287 | 1085031 | MISCNOREV | 02/07/2005 | 8/12 | 11/56 | GeneralBuilding | None | Permitted |
| 391229 | P2625766 | RESBLDGGEN | 11/24/2020 | 9/13 | 12/319 | ResidentialConstruction | New | OnHold |
| 537155 | 1530 | MISCNOREV | 01/02/1998 | 9/12 | 12/44 | Roofing | Repair | None |
| 552914 | 1607443 | FIRESYSTMS | 06/01/2010 | 10/15 | 14/150 | FireProtectionSystem | None | Completed |
| 606720 | 2062839 | COO | 05/11/2015 | 11/15 | 14/88 | None | None | Completed |
| 612926 | 537864 | MECHPERM | 01/02/1998 | 7/10 | 10/74 | MechanicalHVAC | New | None |
| 642269 | SM1620066 | COMBLDGGEN | 06/01/2010 | 11/16 | 15/596 | CommercialConstruction | New | Completed |
| 644679 | 589540 | PLUMBPERM | 01/02/1998 | 8/11 | export only | Plumbing | New | Permitted |
| 644679 | 640540 | PLUMBPERM | 01/02/1998 | 8/11 | export only | Plumbing | New | Permitted |
| 644679 | 705849 | PLUMBPERM | 01/02/1998 | 8/11 | export only | Plumbing | New | Permitted |
| 687351 | 1535 | COMBLDGGEN | 01/02/1998 | 10/14 | 14/105 | CommercialConstruction | None | None |
| 687351 | 1537 | COMBLDGGEN | 01/02/1998 | 10/14 | 14/131 | CommercialConstruction | New | None |
| 696161 | 1563 | COO | 01/02/1998 | 10/14 | 14/58 | None | None | None |
| 734144 | 1894079 | MECHPERM | 11/24/2020 | 9/12 | 11/111 | MechanicalHVAC | None | Permitted |
| 734144 | 1894086 | MECHPERM | 11/24/2020 | 9/12 | 11/111 | MechanicalHVAC | None | Permitted |
| 737908 | 1049023 | ELECPERM | 02/07/2005 | 9/12 | 11/66 | Electrical | New | Completed |

"mapped+key" counts fields mapped to the lexicon, used as the match key, or duplicates of an
export field; every other non-empty field is a recorded class-(c) gap (below).

## Validation

`elephant-cli validate <out>/props --output-csv errors.csv`: **17 of 17 properties, 34 data
groups, 0 errors** (errors.csv has the header only).

## Coverage (field-inventory diff)

`scripts/coverage.py`: 24 permits, **0 unclassified fields (no class-a gaps), 0 value
mismatches** between the raw capture and the output. No class-(b) gaps: every tab of the detail
view is captured. Remaining gaps are class (c), the lexicon has no home for them; the
`property_improvement` class has `additionalProperties: false` and no `source_payload`, so they
stay in the raw capture only:

- valuation (calculated / declared / actual) — not a fee; square footage; description of work;
  project name (A/P Name); residential/commercial flag; priority; dept-of-commerce class
- stage times and staff names; added (intake) date; temp-COO date; expiry date; status date
  and reason text
- parent/child permit links (no permit-to-permit relationship)
- applicants/contacts and Primary Applicant (contractor names): not official identity; Texas
  licence lookup (TDLR/TSBPE) is out of scope, so no company, person or licence is written
- **inspections**: the `inspection` class forbids `source_http_request` and
  `request_identifier`, but the CLI 2 handler engine always injects both, so no inspection can
  be emitted by a v2 handler (lexicon/CLI conflict, to report to elephant-xyz). Only the latest
  passed FINAL inspection of the permit is kept, as `final_inspection_date`.
- plan reviews; Hansen parcel/address keys; zoning and notice overlays; unit/suite text; all
  type-tab attributes (building use, occupancy group, stories, areas, fixtures, SEER, sprinkler
  heads, tanks, trees) — a `structure`/`utility` linkage was not attempted
- **request_identifier**: the CLI 2 handler engine sets every entity's `request_identifier` to
  the parcel's (the BCAD Property ID); the published permits carry the permit number. The permit
  number is in `permit_number`.

## Mapping and unmapped codes

| A/P type | improvement_type | notes |
|---|---|---|
| RESBLDGGEN | ResidentialConstruction | action New (NEW), Addition/Alteration from type-tab flags |
| COMBLDGGEN | CommercialConstruction | same |
| PLUMBPERM / ELECPERM / MECHPERM | Plumbing / Electrical / MechanicalHVAC | |
| FIRESYSTMS | FireProtectionSystem | |
| TREEPERM | VegetationRemoval | action Remove when the permit type says trees are removed |
| DEMO | Demolition | action Remove |
| MISCREV / MISCNOREV | GeneralBuilding | refined from the type-tab permit type: ROOF→Roofing, FENCE→Fencing, ROW drive approach→DrivewayPermit; REPAIR→action Repair |
| COO | null (unmapped) | certificate of occupancy: no lexicon value; completion_date = COO date |
| STORTANKS | null (unmapped) | storage tanks: no lexicon value |

Dates: `Proc. Date`→application_received_date, `Iss. Date`→permit_issue_date,
`Fin. Date`→permit_close_date and status Completed, `COO Iss. Date`→completion_date. Status
without a final date: detail Open→Permitted, Stop Work→OnHold, Closed or EXPIRED→null; export-only→Permitted.
contractor_type null, permit_required true, no fee.

## Linking to BCAD

Exact rules only (`build-prepared.py`); unlinked permits stay unlinked in `build-report.json`:
rule 1 street key + ZIP = one BCAD seed situs; rule 2 blank Hansen ZIP and the street key names
one BCAD account countywide. On an unbiased sample (every 10th of 1,494 in-scope rows, 150):
**76 linked (51%: 69 rule 1, 7 rule 2)**, 2 ambiguous, 5 without a street number, 67 not matched
exactly (4 of them the street exists under another ZIP). Most misses are street-suffix and
format variants (Hansen omits or abbreviates suffixes); a suffix-insensitive rule needs its own
validation in `query-db-loading-matching` before it is used.

## Duplicates

- Published post-2020-11-30 set: 141 Legacy rows issued 2020-11-30..12-01 vs the 145 published
  permits of those days: 0 shared permit numbers (Hansen numeric vs BuildSA), 1 shared
  address+date with a different work type (14622 SWALE: MISCNOREV vs Electrical). The transform
  scope stops at 2020-11-29; the 8,799 Legacy rows issued 2020-11-30..2021-12-31 are not in the
  published set by number and are a separate decision for the operator.
- Accela COSA converted subset: Accela record numbers are `<accela seq>-<Hansen A/P #>`
  (2251739-**2062566** = Legacy TREEPERM 2062566). 193 of 6,663 Legacy rows in the saved windows
  reappear (COO 122, COMBLDGGEN 54, TREEPERM 17). Legacy is the master; drop the Accela copy
  whose suffix equals a Legacy A/P #.

## Throughput (from the stage-1 probe and this run)

Export by day: 4 workers ~241k rows/h; detail pages: 4 workers 664/h (this run 2 workers ~195/h
each). Full index (~1.87M rows) fits in daily or monthly windows within hours; detail pages for
all permits (~2,800 h at 664/h) do not — run the full set export-only and add detail pages for
a scoped subset, or ask DSD for the Hansen export (records request in bexar-sources.yaml).
