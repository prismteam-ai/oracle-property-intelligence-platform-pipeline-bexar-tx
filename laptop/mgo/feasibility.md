# MGO Connect feasibility: Bexar County TX cities (2026-11-30)

Portal: `https://www.mgoconnect.org/cp/search`, driven in the operator's real Chrome
(`Chrome-harvest` profile, CDP 127.0.0.1:9333), one MGO tab, logged in. The page's own session
check `GET https://api.mgoconnect.org/api/v3/cp/session` returned 200; the account shows as
"Admin Prism" (admin@prismteam.ai). No CAPTCHA, Turnstile or other challenge appeared.
Terms: `terms_acceptance_log.yaml` (MGO account login, approved by Utku Ozdil + team, 2026-11-30).

## Method

For each city: State = Texas, Jurisdiction = city, Project Type = Permit, all project statuses
selected (the UI refuses a date-only search: it needs a text field, or Designation / Work Type /
Status together with both dates), Created After / Created Before = a 35-day window, then Search.
One recent window (2026-10-26..2026-11-29), then a 35-day January window going back by year,
stopping at the first empty one. Only page 1 of each probe was fetched (totals come from
`totalRows`). 67 searches at 20-37 s apart plus 0-5 s jitter. Raw responses and receipts are in
`raw-feasibility/`. `feasibility.json` has the per-probe details.

## Per city

| City | MGO id | Recent 35 d rows | Rows per 35-day window (probes, newest to oldest) | Earliest non-empty probe (first row) | First empty probe | Parcel number |
|---|---|---|---|---|---|---|
| Live Oak | 418 | 121 | 139, 116, 105 | 2023-01 (2023-01-03) | 2022-01 | about 59% filled, BCAD-style ids (e.g. 295509, 1120684) |
| Helotes | 159 | gated | none | none | none | none |
| Alamo Heights | 415 | 138 | 123, 150, 123 | 2023-01 (2023-01-03) | 2022-01 | only `48029` (county FIPS) on about 10%, so not a parcel id |
| Leon Valley | 216 | 172 | 83, 124, 100, 114, 121 | 2021-01 (2021-01-04) | 2020-01 | empty |
| Shavano Park | 246 | 60 | 77, 89, 99, 107, 106 | 2021-01 (2021-01-04) | 2020-01 | empty |
| Terrell Hills | 280 | 65 | 53, 58, 65, 105, 119, 87, 20 (2018) | 2018-01 (2018-01-02) | 2016-01 | empty |
| Olmos Park | 139 | 52 | 41, 41, 53, 56, 60, 57, 44 (2018), 26 (2016) | 2016-01 (2016-01-04) | 2013-01 | empty |
| Hill Country Village | 421 | 31 | 16, 35, 27 | 2023-01 (2023-01-03) | 2022-01 | empty |
| Windcrest | 154 | 129 | 87, 88, 69, 108 | 2022-01 (2022-01-03) | 2021-01 | empty |
| Cibolo | 420 | 194 | 202, 266, 350, 227, 328, 258, 191 (2018), 220 (2016), 183 (2013), 113 (2010) | 2010-01 (2010-01-04) | 2007-01 | not checked in detail |

- **Helotes:** for this account the search page shows "Please associate a contractor license to
  your account to search" and the Search button is disabled. It was not worked around. Getting
  Helotes needs an account with an associated contractor license, which is a new gate needing its
  own approval, or another route.
- **Terrell Hills** is a normal MGO Connect jurisdiction (id 280), so mypermitnow.org was not needed.
- **Cibolo** is mostly in Guadalupe County; only part of its rows will be Bexar addresses.
- The real start of history lies between the first empty probe and the earliest non-empty probe.
  The harvest walks every window from the first empty probe, so it finds the exact start.
- One 35-day window is 16-350 rows. A window over 100 rows is paged by the UI's own Next button
  (`OffSet` 100, 200, ...).
- `Created Before` is inclusive: a window ending 2025-02-04 returned rows created on 2025-02-04.

## Columns

UI table: Project Number, Project Name, Work Type, Status, Address, Unit, Designation, Created
Date, Parcel Number.

JSON row fields: `projectID`, `projectUID`, `projectNumber` (permit #), `projectName`,
`projectDescription`, `workType`/`workTypeID`, `designationType`, `projectStatus`/`projectStatusID`,
`projectAddress`, `projectAptSpaceLot`, `projectCity`, `projectState`, `projectZip`, `projectLat`,
`projectLng`, `subdivision`, `lot`, `units`, `parcelNumber`, `dateCreated`, `jurisdiction`,
`totalRows`, plus UI flags.

- **Address:** present on 94-100% of rows in every city; ZIP on about 98%.
- **Parcel:** usable only in Live Oak (see the table).
- **Dates:** only `dateCreated`. Issue, final and expiry dates are not in the search results. They
  would need per-project detail requests, which this pass did not make.
- **Type:** "Permit" includes non-building permits (garage sales, animal tags, food, peddler,
  special events, tree work) alongside building, trade, fence, remodel and new construction.
  `workType` allows filtering downstream. Everything is kept as filed.
- `projectLat`/`projectLng` are mostly empty (Live Oak about 60%, Leon Valley about 16%).

## Provenance

The page's own request, captured with `page.on('response')`/`waitForResponse` while the UI's
Search or Next button is clicked:

```
POST https://api.mgoconnect.org/api/v3/cp/project/search-projects
Content-Type: application/json   (+ the page's own cookie, x-csrf-token, sourceplatform headers)
{"filters":{"JURISDICTIONID":415,"PROJECTTYPEID":3,"STATUSID":"8366,6056,5884,5885,5886",
 "CREATEDBEFORE":"2026-11-29","CREATEDATEAFTER":"2026-10-26","ISADDRESSEXACTMATCH":false,
 "ISUNITEXACTMATCH":true,"ISSUBDIVISIONEXACTMATCH":false,"ISLOTNUMBEREXACTMATCH":false,
 "ISPARCELNUMBEREXACTMATCH":false,"EXPANDED":true},"Rows":100,"OffSet":0,"SortOrder":1}
→ {"data":[ ...rows, each with totalRows ... ],"message":null,"status":"success"}
```

`STATUSID` holds the jurisdiction's own status ids (all of them selected). Some jurisdictions add
`"FILEEXTENSION":"pdf"` from the export radio. The request is recorded exactly as the page sent
it (method, URL, body) with the UTC time, HTTP status, sha256 of the response bytes and the row
count. That is enough for a `source_http_request`. No tokens or cookies are copied out of the
browser; the request is made only by the page's own UI.

## Pacing and incidents

- Floor 20 s plus 0-5 s jitter. The gap counts from the end of the previous request.
- Hill Country Village's first search twice got no response within 120 s (07:02 and 07:19 UTC).
  The pacer treated this as a hard error: a 15-minute cool-down, then the gap raised to 35 s. It
  succeeded at 07:31 on a retry. No 403, 429 or 5xx responses were seen.
- Tabs: before, `kirby.portal.iworq.net` only; MGO added one tab. Tabs for
  `library.municode.com` (Leon Valley MuniDocs) and `www.sa.gov` appeared during the run. They
  were not opened by this job (no opener) and were not touched.

## Decision

Feasible for 9 of the 10 cities: every row has an address and the history goes back 3-16 years.
The full harvest runs one city at a time, oldest window to newest: 832 windows of 35 days, about
1,600 page requests, roughly 90k rows (Cibolo about 44k). Helotes is excluded until a contractor
license is associated with the account.
