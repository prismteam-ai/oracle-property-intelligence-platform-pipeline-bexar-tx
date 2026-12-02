# Bexar County Clerk deed index → County data group (sales history)

Track: **clerk**. Source: Bexar County Clerk Official Public Records, GovOS/Kofile
PublicSearch (`bexar.tx.publicsearch.us`), department `RP`, doc type umbrella `DEED`.
Findings and acceptance record: [`docs/bexar-clerk-findings.md`](./docs/bexar-clerk-findings.md).

## What it produces

Per BCAD property (seed key = BCAD `prop_id`), for every Clerk deed that the property's
BCAD deed history confirms:

| Clerk field | Lexicon |
| --- | --- |
| instrument date | `sales_history.ownership_transfer_date` |
| printed title "SUBSTITUTE TRUSTEE'S DEED" | `sales_history.sale_type = TrusteeNonJudicialForeclosureSale` |
| instrument number | `deed.instrument_number` |
| OPR book / volume / page (pre-instrument era) | `deed.book`, `deed.volume`, `deed.page` |
| printed deed title (OCR snippet) | `deed.deed_type`, `file.document_type` |
| docId | `file.original_url` = `https://bexar.tx.publicsearch.us/doc/<docId>` |
| grantees | `person` / `company` via `sales_history_has_person` / `sales_history_has_company` |

Relationships: `sales_history_has_deed`, `deed_has_file`, `sales_history_has_person`,
`sales_history_has_company` (County data group). The Sales History data group cannot carry
deeds or parties in the live lexicon (see findings).

Never mapped: **consideration** (it is the companion deed-of-trust loan amount, not a
price; never `purchase_price_amount`), grantors (no seller role in the lexicon), legal
description and property address (link evidence only), recorded date/time.

## Link rule (no parcel key on the Clerk index)

A Clerk deed is written under a BCAD property only when that property's BCAD deed history
(`GET /bexar/api/property/property-details/property-deed-history?propertyId=<id>`) lists it:

1. `deed_num` == Clerk instrument number (2000s onward), or
2. `deed_book_id`/`deed_book_page` == Clerk OPR `volume`/`page` (leading zeros and padding
   ignored) for older deeds whose BCAD `deed_num` is `0`.

Address, NCB/lot/block, subdivision and survey/abstract only *find candidates*; they never
link. Everything else stays unlinked and is not written.

## Run

Inputs are Transform v2 prepared ZIPs, one per property (`parcel.json`, `address.json`,
`captures.json`, `captures/clerk-deeds.html` = receipt-backed Clerk rows,
`captures/bcad-deed-history.html` = raw BCAD body).

```bash
E=/path/to/elephant-cli-2/elephant-cli          # Elephant CLI 2, build 94db3af or newer
zip -j transform.zip handler.js
$E transform --input-zip <prop>.zip --transform-zip transform.zip --data-group County --output-zip t.zip
python3 -I tools/assemble_seed.py <prop>.zip t.zip samples/<prop>   # Seed group, see findings
$E validate samples --output-csv errors.csv
node --test handler.test.js
```

`tools/` holds the stage-1 sample tooling (capture runner with receipts, BCAD fetch,
input builder, seed assembler, coverage diff). Clerk pages need the approved browser
profile (`tools/profile.mjs`, Playwright headless shell; set `PLAYWRIGHT_NODE_MODULES`),
one results page per fresh browser context. BCAD HGO is plain HTTPS.

The runtime's `npm run test:transforms` glob (`counties/*/transforms/*.test.js`) does not
reach this directory; run `node --test` on `handler.test.js` until the Bexar tracks are
merged into `counties/bexar/transforms/`.
