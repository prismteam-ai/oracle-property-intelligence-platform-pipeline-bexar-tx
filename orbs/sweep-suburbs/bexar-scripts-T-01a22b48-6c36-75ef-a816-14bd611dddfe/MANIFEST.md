# Bexar suburb permit scripts — thread T-01a22b48-6c36-75ef-a816-14bd611dddfe

Code only; captured PDFs, receipts and staged JSONL stay on the orb. Run order: baseline/make_dl.py → dl_tables.sh → build_base.py; fetch.py → bh_parse.py → bh_monthly.py → bh_stage.py; cg_stage.py.

| path | what it does | source / data group |
|---|---|---|
| baseline/make_dl.py | Writes curl commands for the Atlas parquet parts (property, property_has_address, address; property, properties, property_has_property_improvement) from the tables-root JSON | Atlas County #215 and permits #214 baseline |
| baseline/dl_tables.sh | Generated download script for those parquet parts (the phpi part was fetched separately; make_dl.py now includes it) | Atlas #215 / #214 baseline |
| baseline/build_base.py | Builds base.duckdb: permitted BCAD ids (#214), situs addresses (#215, CAD vs parcel-layer flag), property attributes | Atlas #215 / #214 baseline |
| scripts/fetch.py | Generic receipted downloader (≤2 workers, delay, retry/backoff); writes receipts.jsonl with url, UTC time, status, bytes, sha256 | Balcones Heights council packets (bhtx.gov) |
| scripts/bh_parse.py | Parses Balcones Heights packet text (pdftotext -layout, incl. pdfdetach-extracted portfolio files): building inspection logs (permit # → address) and permit fee/payment reports | Balcones Heights council packets 2017–2025 |
| scripts/bh_monthly.py | Parses Balcones Heights "Monthly Permit Report" tables with pdfplumber word positions (date, permit #, type, name, address, valuation) | Balcones Heights council packets 2020–2025 |
| scripts/bh_stage.py | Merges monthly reports + inspection logs by permit #, drops non-building types, links to one BCAD property, writes staged JSONL with source_http_request / request_identifier | Balcones Heights → permits builder |
| scripts/linker.py | Address normalizer and unique-match linker against #215 parcel-layer situs within city ZIPs; flags first-permit properties vs #214 | Shared linker (Balcones Heights, China Grove) |
| scripts/cg_stage.py | Stages the 8 China Grove Aug 2026 permits (OCR'd image table) and links them | China Grove staff & mayor reports |
| scripts/probe_fetch.sh | Slow receipted curl downloader (desktop UA, configurable delay) used for feasibility probes | China Grove, Windcrest, Universal City, Kirby, Green Valley SUD probes |
| scripts/probe_cdx.sh | Wayback CDX lister with retries | Windcrest, Converse, Universal City, Olmos Park Wayback checks |
| scripts/probe_dcnames.sh | Enumerates CivicPlus DocumentCenter IDs and prints resolved document slugs | Olmos Park DocumentCenter |
| scripts/probe_wixlinks.py | Extracts filesusr.com PDF links and nearby text from Wix meeting pages | China Grove meeting documents |
| scripts/probe_wixanchors.py | Extracts Wix PDF anchors with their link text or preceding labels | China Grove meeting documents |
| scripts/probe_cg_urls.txt, probe_cg_urls2.txt | URL lists (inputs to probe_fetch.sh) | China Grove |
| scripts/probe_wc_urls.txt | URL list for probe_fetch.sh | Windcrest CivicClerk |
| scripts/probe_uc_urls.txt, probe_uc_urls2.txt | URL lists for probe_fetch.sh | Universal City |
| scripts/probe_kirby_urls.txt | URL list for probe_fetch.sh | Kirby council packets |
| scripts/probe_gv_urls.txt | URL list for probe_fetch.sh | Green Valley SUD board packets |
