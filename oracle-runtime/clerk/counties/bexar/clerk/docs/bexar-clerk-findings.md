# Bexar County Clerk deed transform — findings (stage 1, 2026-11-26)

- CLI: Elephant CLI 2 `2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`
  (operator choice). Transform v2 handler, `--data-group County`.
- Lexicon: `https://lexicon.elephant.xyz/api/manifest` (loaded live by `validate`);
  County `bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq`,
  Seed `bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu`,
  Sales_History `bafkreibpwb4ohxbeklpmzcdmbjv5ifnqpcqcilboohdqfctufqpwyymob4`.
- Egress: operator-approved US VPN (Houston TX). Clerk: approved browser profile, one
  results page per fresh context; first HTTP status 200 on all 5 pages this session.
- Parser version: `bexar-clerk-deed/1`.

## Validation

`elephant-cli validate samples` → 11 properties processed, 11 succeeded, **0 error rows**
(exit 0). Each property also validated alone: 0 rows each.

## Samples (11 linked properties, 9 unlinked negatives)

Captures: 5 Clerk day pages (2026-01-15, 2026-02-18, 2025-05-05 offset 0 of 424,
2026-11-17, 1990-01-05), all ready (rows in requested range, rows == expected), ~5–6 s
each; 11 × 2 BCAD calls (detail-data 2026, deed-history), all HTTP 200.

| BCAD prop | Instrument | Variability case | Link basis | deed_type | Grantees written |
| --- | --- | --- | --- | --- | --- |
| 641077 | 20260007761 | builder LLC → couple, legal only (no Clerk address) | deed_num | Warranty Deed | 2 person |
| 606041 | 20260007731 | couple → family revocable trust (+ trustees) | deed_num | — (no title in snippet) | 4 person, 1 company |
| 426080 | 20260028625 | substitute trustee's deed (foreclosure) | deed_num | Trustee's Deed, sale_type TrusteeNonJudicialForeclosureSale | 0 ("PALISADES" single token, unmapped) |
| 1101868 | 20260029189 | estate/executor wording in body, title is WD | deed_num | Warranty Deed | 1 person |
| 685633 | 20260008144 | quitclaim to bank-trust | deed_num | Quitclaim Deed | 2 company |
| 618139 | 20260029486 | transfer on death deed (title before recording stamp) | deed_num | Transfer on Death Deed | 1 person (suffix II) |
| 662648 | 20250079974 | correction special warranty deed | deed_num | Correction Deed | 2 person |
| 141399 | 20260008521 | LLC → person with JR suffix | deed_num | Special Warranty Deed | 1 person (Jr.) |
| 562789 | 20260007740 | foreclosure per BCAD, marginal reference on Clerk | deed_num | — | 1 company |
| 380983 | 20260007864 | SWD with vendor's lien, consideration printed | deed_num | Special Warranty Deed | 1 company |
| 659295 | 1861702 (1990) | OPR volume/page era, BCAD deed_num 0 | volume 4732 / page 483 ↔ BCAD book 4732 / page 0483 | — | 1 person |

Unlinked (not written, by design): gift deed 20260008372 (5 address candidates, none list
it), deed in lieu 20250079968 (no address, legal search no candidate), 3+ grantees
20260007730, company→company 20260007786 (candidate 387962 does not list it), government
grantee 20260029048 (candidate 108409 does not list it), survey/acreage 20260007726,
condo 20260224164 (recorded 2026-11-17; BCAD has not posted it yet — retry later, not
dead), OPR 1990 1859225 and 2000 #72 (no address, no candidate), pre-1900 1850183.

## Linking to BCAD — how a Clerk record reaches a property

The Clerk index has no parcel key (the `parcel` array is empty on every row seen).
Measured link evidence:

1. **Instrument number** — BCAD deed history `deed_num` equals the Clerk instrument number
   for 2000s+ deeds (10/10 linked samples). Exact, deterministic.
2. **OPR volume/page** — older BCAD rows carry `deed_num = 0` and `deed_book_id` /
   `deed_book_page` (space-padded, page zero-padded) that equal the Clerk `volume` / `page`
   (1/1 linked sample, 1990). The Clerk `legals[].lglBook/lglPage` ("Reference - 20003 /
   1744") is the **plat** reference, not the deed's volume/page; never use it to link.
3. **NCB / lot / block, subdivision, address** — candidate finders only. BCAD legal
   (`NCB 17134 BLK 4 LOT 16 VOELCKER RANCH UT-3B`) and Clerk legal (`Subdivision Name …
   Lot … Block …`) use different forms, and Clerk addresses are partial (75% of rows have
   none). Name/address/legal agreement never links on its own.

BCAD `deed_dt` equals the Clerk **instrument** date on 9/9 samples where BCAD has a date (2 have `deed_dt` null), never the recorded date; and BCAD posts a deed weeks
after recording (2026-11-17 deeds not yet in BCAD on 2026-11-26).

**Full-run recommendation:** do not search per deed. The BCAD track already pulls
deed history for every account (~14 h at 32 workers). Build the link table from it
(`deed_num` → prop_id; `(volume, page)` → prop_id), join the Clerk day-slice index to it,
and write only joined rows. A Clerk instrument listed under more than one prop_id
(multi-parcel conveyance) is written under each listed property. Unjoined rows go to the
unlinked ledger with a reason (`not-in-bcad-deed-history`, `recorded-after-bcad-snapshot`,
`placeholder-date`, `non-unique-pre-2000-doc-number`) and are re-joined after the next
BCAD refresh. HGO free-text search (`search-zip?searchText=`) is fuzzy and capped at
15,000 rows; it was used only to find samples.

## Field coverage (field-inventory diff, `tools/coverage.py`)

All leaf fields of the 11 linked Clerk rows: **262 mapped, 215 link-evidence only,
83 lexicon gap (class c), 520 portal metadata, 0 unclassified**. No class (a) extractor
or class (b) capture gaps remain. Every grantee became a person/company except one
single-token name. Note: the lexicon classes here have no `source_payload`, so class-(c)
values stay only in the receipt-backed raw capture.

Lexicon gaps (class c):

| Field | Why |
| --- | --- |
| grantor | `sales_history_has_person/company` has no buyer/seller role; grantees only are written |
| recorded date / time | one date slot; instrument date used (matches BCAD `deed_dt` 9/9) |
| consideration | companion loan amount, not a price; no lexicon field, never `purchase_price_amount` |
| legal description, NCB/lot/block, subdivision, survey/abstract/acres | no home without a `property` entity (requires `property_type`, unknown from the Clerk) |
| marginal references (related instruments) | no deed→deed relationship |
| return-to name/address | no party role |
| page count | no field |

## Lexicon / CLI findings that affect every Bexar track

1. **`Bexar` is not in the `county_name` enum (address) nor the `county_jurisdiction`
   enum (unnormalized_address).** Elephant CLI 2 seed mode writes `county_name: "Bexar"`
   and fails validation (18 rows on one seed: county enum + the normalized-address
   variant's required fields + unused `property_seed`/`unnormalized_address` files).
   `tools/assemble_seed.py` writes the Seed group as `address_has_parcel` with
   `address = {unnormalized_address}` (no county) + `parcel`, which validates. A lexicon
   change adding Bexar is needed before `county_name` can be set; the BCAD track owns the
   canonical seed and this output must be re-rooted onto it before hash.
2. **Sales_History data group cannot hold deeds.** It requires `property_has_file`, its
   `property_has_sales_history` points at the `sales_history_to_file` schema, and it has
   no deed/person/company relationships. Deed records therefore use the County group,
   which overlaps with the BCAD/county County group (one archive per county/group): the
   merge with the BCAD County output must happen before hash.
3. CLI 2 handler mode writes no Seed group; `--data-group` selects one group per run.
4. A public IPFS gateway (filebase) returned the wrong body for the Sales_History CID;
   always verify schema bytes against the CID.

## Deed-type mapping (from the printed title in the 199-char OCR snippet)

Coverage on 4,986 saved DEED rows: 1,967 titled (39%) — Warranty 1,159, Special Warranty
668, Trustee's 51, Quitclaim 25, Gift 23, TOD 17, Personal Representative 15,
Correction 4, Deed in Lieu 3, Administrator's 2; 3,019 without a title in the snippet
(left unset; `file.document_type = ConveyanceDeed`). "Deed without warranty" has no enum
value and stays unset. Unmapped-party inventory: 44 "A B & C D" couples, 3 single tokens
(of 7,357 grantees); couples are not split, to avoid guessing names.

## Not done in stage 1 (by instruction)

No full collection, hash, CAR, export-tables, upload, Atlas PR, Query DB or Persist write,
commit or push. Step 7 of build-county-transform (sample hash + export-tables) is pending.
