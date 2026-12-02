# Bexar scripts from thread T-01a22cc0-105f-767f-9eb3-8dfb8784b458 (UNT-SA)

Source/data group for every file: **UNT-SA**, City of San Antonio "Buildings $100,000 and over" pages in "San Antonio Monthly Reports" on the UNT Portal to Texas History (texashistory.unt.edu, UNTGD/TXPUB), pre-1998 San Antonio permits. Code only; no data, receipts or outputs.

Dependencies not included (written by the permits builder thread T-01a21a84-14a0-7395-a057-3f6eebe9e7b0, expected in `unt-sa/lib/`): `addr_norm.py`, `situs_link.py`, and the BCAD situs index `situs.tsv` (county7). System tools: tesseract 5, ImageMagick 7 (`magick`), Python 3 standard library.

- `unt-sa/oai_harvest.sh` — OAI-PMH ListRecords harvester for one portal set, follows resumption tokens at a 3 s pace; used to find the series (UNT-SA discovery).
- `unt-sa/oai_harvest_dates.sh` — same harvester restricted to a from/until datestamp window; this is what found the 243 "San Antonio Monthly Reports" items (UNT-SA discovery).
- `unt-sa/find_series.py` — scans harvested OAI XML for the A1250.93S / San Antonio Monthly Reports records and lists date, ARK, title (UNT-SA discovery).
- `unt-sa/fetch.py` — polite single-worker cached HTTP fetcher (>=3.2 s between requests, retries on 429/5xx) that appends receipts (URL, UTC time, status, sha256, bytes) (UNT-SA collector).
- `unt-sa/pages.py` — lists a report's IIIF manifest canvases and the portal's OCR annotation text per page (UNT-SA page discovery).
- `unt-sa/dl_pages.sh` — supervisor loop that downloads every page image in pages_todo.tsv through fetch.py (UNT-SA collector).
- `unt-sa/classify.py` — OCRs the top of each downloaded page and flags "$100,000 AND OVER" pages (UNT-SA page classifier; superseded by run_pages.py).
- `unt-sa/extract.py` — row parser: tesseract word geometry, header-column detection, permit-anchored rows (date, permit, owner, house, street, unit, valuation, contractor, description), 3-render majority vote with per-field agreement (UNT-SA parser).
- `unt-sa/run_pages.py` — per-page driver: classifies each downloaded page and runs extract.vote on $100k pages, appending raw rows and a pages-done log (UNT-SA parser driver).
- `unt-sa/worker.sh` — shell loop running run_pages.py for a set of years until downloads finish; run as orb services (UNT-SA supervisor).
- `unt-sa/clean_link.py` — cleans OCR fields (permit, date, house, street, valuation, improvement type, non-building exclusion) and links to BCAD prop_ids: address unique countywide (SitusIndex raw/normalized) plus suffix-omitted-unique-countywide (UNT-SA linker).
- `unt-sa/finalize.py` — builds the deliverable: month quality gate, in-set dedupe, OCR-disagreement link withholding, source_http_request receipts, rows/links/summary files (UNT-SA build).
- `unt-sa/quality.py` — per-month OCR quality proxy (permit shape, valuation >= 100k, address present) (UNT-SA analysis).
- `unt-sa/check/run.py` — re-extracts chosen pages (cov:ark:seq) for hand checks against the page images (UNT-SA accuracy check).
