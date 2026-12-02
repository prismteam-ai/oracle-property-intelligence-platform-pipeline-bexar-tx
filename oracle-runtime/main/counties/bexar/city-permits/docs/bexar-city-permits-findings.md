# Bexar County, TX — city-permits transform findings (stage 1, samples only)

- Date: 2026-11-26. Egress: operator-approved US VPN (Houston, TX).
- CLI: Elephant CLI 2 `2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`
  (aarch64-apple-darwin), `transform` and `validate` only. No hash, upload or Atlas work.
- Lexicon: `https://lexicon.elephant.xyz/api/manifest` (live). Property Improvement group
  `bafkreicyzywzwhmguojpi2otgrwsyi37le3u4lnavljbxu76cnrudxaxfu`, Seed
  `bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu`, class
  `property_improvement` `bafkreid5jnt3qgp4qmb4iea6klbdpprd6evpgrpc3gofseol4s3kdljeam`.
- Target shape: published `TX/bexar/property_improvement` (Atlas page `counties/TX/bexar.json`,
  tables `baguqeera7swnzh6v6cujrdxz7ty7yye52xphbalqyevq6o7ig3tq433g3waa`): Seed root +
  `property` → `property_improvement` via `property_has_property_improvement`, with the
  county-group `property` record reused.

## Samples

Captures live outside Git under `/tmp/bexar-transform-city-permits/samples/` with receipts
(exact request, status, bytes, sha256).

| Source | Captured | Extracted | Linked to BCAD | Unlinked (reason) |
|---|---|---|---|---|
| SmartGov Converse | 7 detail pages | 7 | 7 (geo_id+situs) | 0 |
| SmartGov Universal City | 6 detail pages | 6 | 5 (prop_id+situs) | 1 (prop_id_not_in_bcad: Guadalupe CAD id) |
| Leon Valley PDFs | 4 PDFs, 3 layouts (2021 no date, 2022 with Created, 2026 business/contact) | 502 rows, 502/502 project numbers | 16 of a 24-row spread (6 per PDF) | 7 address_no_bcad_match, 1 address_ambiguous |
| Cloudpermit Balcones Heights | 1 search (all 37 public records) | 37 | 35 (prop_id+situs) | 2 (prop_id_not_in_bcad) |
| Bexar SWQ layer | 1 page (2,000 of 3,231 features) | 8 chosen by status spread | 5 (point_in_parcel) | 3 (point_no_parcel) |

Transform output: 48 BCAD properties, 64 `property_improvement` records (3 linked parcels
held only out-of-scope records, 1 out-of-scope record shared a parcel). Property types:
SingleFamily 32, LandParcel 26, Duplex 3, VacantLand 2, MultipleFamily 1 (per permit).

## Validation

`elephant-cli validate <out>` over all 48 property directories: **48 succeeded, 0 errors**
(2 data groups per property). Every seed root reproduces the published property CID of the
county group (48/48) and every `property` record its county CID (48/48), checked by
recomputing dag-json CIDs locally (no `hash` run).

## Field coverage (field-inventory diff)

`coverage/field_inventory.py`: raw capture inventory (SmartGov container text nodes, PDF
row words, every JSON key) vs extracted record vs output. **No class (a) or (b) gap
remains** on 64 checked permits.

| Source | Permits | Fields | Mapped | Lexicon gap (c) | Withheld |
|---|---|---|---|---|---|
| SmartGov Converse | 7 | 117 | 63 | 47 | 7 |
| SmartGov Universal City | 5 | 94 | 40 | 37 | 17 |
| Leon Valley | 12 | 104 | 70 | 22 | 12 |
| Cloudpermit | 35 | 483 | 238 | 245 | 0 |
| Bexar SWQ | 5 | 39 | 16 | 18 | 5 |

Per-permit result (mapped+gap+withheld/total) is in `/tmp/bexar-transform-city-permits/work/coverage.json`.

### Mapping

| Lexicon property | SmartGov | Leon Valley | Cloudpermit | SWQ |
|---|---|---|---|---|
| permit_number | Record Number | Project | Record No | PERMIT_NUMBER |
| improvement_type / action | Record Type | Project Type | Category + Work Type/Target | constant `SiteDevelopment` |
| improvement_status | Status (Closed → Completed only if issued) | Status | State | PERMIT_STATUS |
| application_received_date | Submitted (else Created) | Created (2022-11+ layouts) | Submitted (UTC → Texas day) | — |
| permit_issue_date | Issued | — | — | ISSUED_DATE |
| permit_close_date | Closed | — | — | — |
| fee | — (`Current Fees` is the balance due) | Total Fees | — | — |
| permit_required | true, except ZoningVerificationLetter/Variance (omitted) | true | same | true |
| contractor_type, completion_date | null (no source) | null | null | null |

### Lexicon gaps (class c: kept in the raw record, not in output — the class has no `source_payload`)

- SmartGov: Reference Number, Module, Created, Approved, Application Expires, Project
  Information (city instruction text), Parcel Detail URL, notes and attachment names.
- Leon Valley: report generated time and report period.
- Cloudpermit: Application Id, Permit Type (B/P), Project Name, Created, Location point,
  Municipality Number, Entity Type.
- SWQ: PROJECT_NAME, PLAT_ID, CITY, RECEIVING_WATERS, OBJECTID, ANTICIPATED_START/STOP_DATE.
- No improvement_type for certificates of occupancy (Leon Valley 49, Cloudpermit 4 in all
  extracted rows) or signs (Leon Valley 25, Cloudpermit 4): kept with `improvement_type: null`.
- No work-description or valuation field is printed by any of these sources.

### Withheld (personal data or policy, never written)

- Leon Valley applicant e-mail and phone: dropped at extraction (by column), leak check 0.
- SmartGov contacts with role "Parcel Owner of Record" (owner names); SWQ
  PROPERTY_OWNER_ADDRESS (owner mailing address).
- Contractor / submitter names (SmartGov contacts, Leon Valley Business Name): not written.
  Texas has no general-contractor licence registry to resolve them; permit-copied
  contractors are never persisted (`property_improvement_has_contractor` not emitted).

### Unmapped-code inventory (all 560 extracted records through the handler)

0 unmapped type or status warnings. Excluded as not property improvements (111): Food
Permit 71, Garage Sales 29, Animal Tag 7, Impact Fee 3, Bulk Water Permit 1.

## Shape differences and open decisions (operator)

1. `request_identifier`: Elephant CLI 2 handler mode stamps every entity with the parcel's
   identifier (BCAD Property ID). The published San Antonio group carries the permit
   number. Both validate; pick one before publication.
2. SWQ links use point-in-parcel on today's BCAD polygons. SWQ permits are project-level
   (often a whole subdivision), so the containing parcel can be one lot of the project.
   Decide whether to publish these links or keep SWQ unlinked.
3. Cloudpermit: the portal sends the search as `application/transit+json`, which the
   lexicon's `source_http_request.headers.content-type` enum cannot state. The same
   endpoint answers the plain-JSON request (`application/json`) with the same 37 records,
   so the capture uses that request.
4. Linked Property IDs that are missing from the published county group (the approved
   BCAD-roll gap) are skipped by `prepare/build_inputs.py` and wait for the county seed
   stage. None occurred in the samples.
5. Universal City: a numeric parcel id is kept only when BCAD has that Property ID **and**
   its situs matches the printed address; others (Guadalupe CAD ids) stay unlinked.

## Replay / tests

- `node --test transform/handler.test.mjs`: 8/8 pass (synthetic records, no captured data).
- These tests sit under `counties/bexar/city-permits/transform/`, outside the
  `counties/*/transforms/*.test.js` glob of `npm run test:transforms`; wire them in when
  the Bexar tracks are merged.
