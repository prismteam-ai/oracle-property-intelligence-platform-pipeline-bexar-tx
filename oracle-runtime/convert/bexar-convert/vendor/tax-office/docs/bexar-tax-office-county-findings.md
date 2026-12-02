# Bexar County, TX — Tax Office (ACT) transform findings (2026-11-26)

- Source: Bexar County Tax Assessor-Collector, ACT webdev, `https://bexar.acttax.com/act_webdev/bexar/`:
  `reports/jurisdictiondetail.jsp?can={CAN}&ownerno=0` (mapped) and `showdetail2.jsp?can={CAN}`
  (captured for the inventory; nothing mapped). Plain HTTPS, no challenge, no account, no terms
  accepted. Egress: operator-approved US VPN, Houston TX (AS212238).
- CLI: Elephant CLI 2, `elephant-cli 2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`,
  used for `prepare`, `transform` and `validate`. No `hash`, `export-tables` or upload in this run.
- Lexicon: live manifest `https://lexicon.elephant.xyz/api/manifest`. County group
  `bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq`, Seed group `bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu`.
- Scope: Tax for tax years **2003–2020**, in the County group, on the published property.
  BCAD writes 2021–2026.

## Samples (20 accounts: 19 transformed, 1 not on the Tax Office roll)

Taken from the BCAD track's sample list plus two accounts from the 24-account tax comparison
set. Seed and property records are the published Atlas rows.

| BCAD Property ID | CAN | case | years on page | tax rows 2003–2020 | yearly tax written / withheld | fee / city evidence |
|---|---|---|---|---|---|---|
| 348368 | 056820510170 | normal A1 | 2003–2026 | 18 | 5 / 13 | no breakdown printed |
| 733934 | 191790060790 | homestead | 2004–2026 | 17 | 17 / 0 | city |
| 660971 | 176000230340 | over-65 freeze | 2004–2026 | 17 | 17 / 0 | city |
| 686159 | 180270160020 | DV4 + OV65 + DRH | 2004–2026 | 17 | 17 / 0 | city |
| 313057 | 050713040190 | disabled (DRH) | 2004–2026 | 17 | 17 / 0 | city |
| 105215 | 005210160070 | exempt EX-XV (church) | 2005–2026 | 16 | 16 / 0 (levy 0) | no breakdown |
| 742014 | 194000461000 | exempt EX-XV (city ROW) | 2005–2026 | 16 | 16 / 0 (levy 0) | no breakdown |
| 122010 | 018840000041 | exempt senior apartments | 2005–2026 | 16 | 16 / 0 (levy 0) | no breakdown |
| 1413859 | 059603600054 | fourplex, account created 2024 | 2024–2026 | 0 | – | fee line |
| 1450500 | 040163550040 | builder inventory, 9 entities, created 2026 | 2026 | 0 | – | fee line |
| 612402 | 163310080450 | vacant lot | 1999–2026 | 18 | 18 / 0 | city |
| 387208 | 070920760080 | vacant lot with unit number | 2004–2026 | 17 | 4 / 13 | no breakdown |
| 483708 | 114340004770 | commercial F1 | 2004–2026 | 17 | 17 / 0 | city |
| 452167 | 102340000012 | industrial F2 | 2004–2026 | 17 | 17 / 0 | city |
| 250913 | 047030000052 | rural ag, HS + OV65 | 2004–2026 | 17 | 4 / 13 | fee line |
| 309723 | 050553000030 | rural ag, HS | 2004–2026 | 17 | 4 / 13 | fee line |
| 1314505 | 051400000734 | ag land D2, created 2020 | 2020–2026 | 1 | 0 / 1 | no city |
| 341955 | 051973020441 | mobile home | 2004–2026 | 17 | 5 / 12 | fee line |
| 1083318 | 177380410250 | 10 taxing units, HS, created 2007 | 2007–2026 | 14 | 14 / 0 | city |
| 1462199 | 040061110010 | created after the 2026 roll | – | – | – | `Invalid account` (NO_ACCOUNT) |

Capture: 20 accounts, 1 worker, 2 GETs each, 2.1–4.0 s per account. 19 READY, 1 NO_ACCOUNT,
0 retries, 0 errors. Pages are 64–95 KB (levy) and 69–78 KB (detail). The trimmed input is
152 KB for the 19 accounts, against 684 KB of full pages. Transform time per account in
CLI 2: median 0.74 s, p95 0.82 s.

## Results

- `elephant-cli validate` over the 19 samples: **0 error rows**, 19/19 succeeded.
- Reused records: property, parcel and address get the published Atlas CIDs on 57 of 57
  records. This was checked by computing each record's dag-json CID locally
  (`scripts/record_cid.py`), not by running `hash`.
- Full-page and trimmed input give byte-identical output (690 files).
- Records: 269 `tax` rows (2003–2020). Market value is on 269/269. Yearly tax is written on
  204 and withheld (`null`) on 65 under the fee rule.
- Coverage (`scripts/coverage_diff.py`): 4,084 raw values. 742 extracted and checked in the
  output; 65 withheld under the fee rule; 1,345 class (c) gaps; 1,932 documented exclusions;
  **0 class (a) or (b) gaps**.
- `node --test transforms/data_extractor.test.js`: 7/7 pass. The Node replay is identical to
  the CLI 2 output.

## Mapping

| lexicon `tax` field | from the levy page year row |
|---|---|
| `tax_year` | Year (2003–2020 only) |
| `property_market_value_amount` | Market Value |
| `yearly_tax_amount` | Tax Levy, under the storm-water fee rule below |
| `period_start_date` / `period_end_date` | calendar year, as in the BCAD track |
| `property_building_amount`, `monthly_tax_amount` | `null` (required by the lexicon, not printed) |
| `source_http_request` | the levy request (CAN in the query) |
| `request_identifier` | BCAD Property ID. CLI 2 sets it from the seed; the CAN is in `source_http_request` |

**Storm-water fee rule.** The Tax Office's yearly `Tax Levy` includes the Federal Stormwater
Fee, a non-ad-valorem charge. The 2021–2026 cross-check shows this every year
($13.14 / $22.22). Bexar County approved the fee in 2008. It is charged only on improved
land in unincorporated Bexar and never on property exempt from ad valorem tax
(bexar.org Stormwater Quality program page and FAQ). The page splits out the fee only for
years with an open balance. So for 2003–2020:

- 2003–2007: the levy is written.
- 2008–2020: the levy is written when it is 0, or when the printed breakdown shows a city
  and no fee line.
- Otherwise `yearly_tax_amount` is `null` and the levy is counted as withheld.

Residual risk: an account annexed into a city after a given year may have paid the fee in
that year. The receipt route (`requests/receipt/composite_prepare.jsp`, POST) yields a
session-bound PDF payment record with payer details. It is not usable as a fee source.

## Cross-check of BCAD 2021–2026 (no records written)

`scripts/bcad_crosscheck.py` compares the Tax Office year-row levy with the BCAD track's
`yearly_tax_amount` on 94 account-years: **78 exact to the cent**. All but one of the 16
differences have known causes:

- storm-water fee in the Tax Office levy: 341955 +$13.14 in every year 2021–2026, 1413859
  +$22.22 in 2025–2026;
- 250913: fee plus the adjusted OV65 freeze ceiling (+$15.47 to +$21.87);
- 1450500 (2026): −$381.17, an ISD the Tax Office does not collect, net of the $13.14 fee;
- **unexplained:** 452167 (2022) +$10.00. Possibly a fee or supplement; it needs one look
  at the BCAD 2022 detail before the BCAD track relies on that year.

## Lexicon gaps (class c) and exclusions

- **Exemption codes per year** (`HOM`, `O65`, `CAP`, `DRH`, `VET`, `VTX`, `EXXV`, `XMP`,
  `NCAP`): `tax` has no exemption-code field. `tax_exemption` is reachable only through a
  per-year `tax_jurisdiction`, and the page prints none before 2021. Counts over 2003–2020
  account-years: HOM 132, O65 49, EXXV 24, CAP 21, DRH 14, XMP 12, VTX 1.
- **Payment status** (Total Paid, Remaining Levy, Remaining Fees, Total Due): no lexicon field.
- **Taxable value, exemption amount, land/improvement split before 2021**: not printed.
- **Storm-water fee amount**: no lexicon field. For 2021+ it is visible on the breakdown only.
- **Excluded:** year rows 2021–2026 (BCAD track; cross-check only); year rows before 2003
  (out of scope; 4 rows on 612402, 1999–2002); breakdown rows (all 2021+ on the samples);
  the detail page (current year 2026 only: values, owner name and mailing address, last
  payer, payment status, lawsuits and judgments, office boilerplate).

## Unmapped-code inventory

- Exemption codes: all are gaps, as above. No code needs a mapping, because no field takes them.
- Jurisdiction names seen (2021+ breakdowns): ALAMO COMM COLLEGE, BEXAR COUNTY, CITY - SAN
  ANTONIO, CONVERSE, EAST CENTRAL ISD, EMER.SERV.DIST. #2, EMERG.SERV.DIST#10/#12/.#4,
  FED STMWTR FEE, HOSPITAL DISTRICT, JUDSON ISD, NORTH EAST ISD, NORTHSIDE ISD, ROAD AND
  FLOOD, SA RIVER AUTHORITY, SAN ANTONIO ISD, WESTSIDE 211 SID. These are used only for the
  city and fee evidence. Cities are matched from a list of Bexar municipalities, both as
  `CITY - <NAME>` and as a bare name (for example `CONVERSE`).

## Before a full run

- Seed: every account needs its published seed, its published County property record and
  its CAN (BCAD geo_id). The published tables carry no geo_id; take it from the BCAD account
  list export (`docs/bexar-sources.yaml`, parcel.account_list_source).
- Calls: 1 per account (levy only) at the measured 4 workers, about 9k accounts/h. Accounts
  whose first year is 2021 or later get no rows; skipping them needs the account creation
  year, which the published data does not hold.
- Merge: this group's `tax_<year>` files and the BCAD track's `tax_2021…2026` belong in the
  same County archive per property. Combine them before `hash` with one shared `property.json`.
  BCAD writes its own property record; decide which property record the final County archive
  carries.
