# Bexar scripts from orb thread T-01a2191e-7367-765d-959d-e5c6565a62f4

Code only. Secrets are read at run time from ~/.config/bexar/.secrets-filebase.env (FILEBASE_ACCESS_KEY, FILEBASE_SECRET_KEY, FILEBASE_BUCKET); none are embedded. Paths such as /home/user/... and ~/bexar-data are this orb's layout.

| path | what it does | source / data group |
|---|---|---|
| county-publish/stage1.sh | Runs county-publish.md stage 1 (bexar-convert build of the County group) with the venv Python; stops on first failure | County group (Atlas #187/#190/#197) |
| county-publish/stage2.sh | Stage 2: waits for stage 1 READY.json, runs upload_county.sh (CAR, tables, readback), then copies the CAR to the Filebase bucket | County group |
| county-publish/carobj.sh | Copies the run2 County CAR to the Filebase bucket early (same key stage2 uses) | County group |
| county-publish/import-car.sh | Uploads the run2 CAR as <root>.import.car with x-amz-meta-import=car so Filebase unpacks and pins the DAG | County group |
| county-publish/import-tables.sh | Uploads tables-import.car (rooted at the tables root) with import=car metadata | County group tables |
| county-publish/tables-up.sh | Uploads run2/tables to Filebase Kubo RPC with upload_county.sh's command and env | County group tables |
| county-publish/tables-car.mjs | Builds one CARv1 rooted at the County tables root: tables.car blocks plus every Parquet part as a raw-leaves UnixFS DAG | County group tables |
| county-publish/readback.py | Reads back root, first/last shard and first/last property of a County archive by CID via ipfs.filebase.io, hashed | County group verification |
| county-publish/tables-readback.py | Reads back a CountyTables root and each part's root block by CID, hashed with the part's codec | County group verification |
| county-publish/pinls.sh | Filebase Kubo RPC pin/ls for one CID (token built from env, never printed) | County group verification |
| county-publish/fetch-parts.sh | Syncs the county-build parts from Filebase until MANIFEST.txt appears, then idles | County group build inputs |
| county-publish/untar-vendor.py | Extracts bexar-convert/vendor/ from the concatenated county-build tar, fixing read-only modes | County group build inputs |
| county-publish/place-tables.py | Places downloaded published County tables where fetch-county-tables.py expects them, checking bytes/CIDs | County group baseline |
| county-publish/fetch-tables.py | Downloads every part of the published Bexar County tables by CID from the Filebase gateway | County group baseline |
| county-publish/fetch-county-tables.py | Fetches published County tables listed in a tables-root block (parallel, size-checked) | County group baseline |
| county-publish/pr162-edit.py | Rewrites the Atlas PR #162 body with the merge-order note (reads /tmp/pr162-body.md) | County group PR text |
| county-publish/bexar-text.py | Edits county-coverage/parcel-counts.csv notes text | County coverage report |
| baseline/fetch-parts.py | Fetches named tables of a CountyTables root (property_improvement or county) by CID from ipfs.filebase.io, size-checked | #199/#202 baselines for first-permit counts |
| clerk/probe.mjs | Opens one Bexar Clerk deed-index results page through the approved profile to test Cloudflare from the GCP IP (result: 403 challenge) | Clerk deeds feasibility test |
| smartgov/smartgov-capture.mjs | SmartGov (Converse, Universal City) permit detail capture with the approved browser profile, one worker | property_improvement: Converse/UC SmartGov |
| smartgov/sg-supervise.mjs | Supervisor v1 for the SmartGov rest run: one capture worker, resume by receipts, stop on 403/405/429/challenge | property_improvement: SmartGov |
| smartgov/sg-supervise2.mjs | Supervisor v2: staged gap schedule, 15-min backoff on 405, stop on challenge | property_improvement: SmartGov |
| smartgov/sg-parcel-probe.sh | Probes SmartGov anonymous parcel search -> parcel detail application list, 1 worker, spaced | property_improvement: SmartGov parcel pages |
| smartgov/sg-firstpass.sh | First pass over target streets: parcel search -> parcel detail, 4 s gaps, deadline, stop on non-200 | property_improvement: SmartGov parcel pages |
| smartgov/sg-parse-detail.py | Parses SmartGov ParcelDetail pages into application rows (number, type, status, dates, BCAD ID) | property_improvement: SmartGov parcel pages |
| smartgov/sg-firstpass-score.py | Scores the first pass against the #199 baseline (first-permit properties per 100 requests) | property_improvement: SmartGov parcel pages |
| smartgov/uc-links.py | Builds Universal City links {ap_number, bcad_prop_id, rule} for issued permits missing from #199 at single-BCAD situs | property_improvement: Universal City SmartGov (#202) |
| leon-valley/lv-parse.py | Parses Leon Valley monthly permit report PDFs (2021-2026 layouts) into permit rows | property_improvement: Leon Valley reports |
| leon-valley/lv-link.py | Links Leon Valley permits missing from #199 to single BCAD IDs by situs | property_improvement: Leon Valley reports |
| swq/swq-select.py | Selects lot/residence-level records from the Bexar County SWQ_Permits layer | property_improvement part 5: Bexar County stormwater permits |
| swq/swq-pip.py | Point-in-parcel lookup of each SWQ point on maps.bexar.org Parcels, 1 worker, resumable | property_improvement part 5: stormwater permits |
| swq/swq-link.py | Keeps points inside exactly one residential/single-lot BCAD parcel; marks first-permit vs #202 | property_improvement part 5: stormwater permits |
| swq/swq-check.py | Verifies each link (house number+street vs situs, lot/block vs legal) and prints a random spot check | property_improvement part 5: stormwater permits |
| suburbs/kirby-ocr.sh | OCRs each page of a council-packet PDF (pdftoppm 150 dpi + tesseract) into per-page text | Suburb permit-history search (Kirby) |
| util/grab.sh | curl GET to a file plus a JSON receipt (url, status, bytes, sha256, time) | Shared capture helper |
| util/bexar_cap.sh | curl GET with browser UA plus a JSON receipt | Shared capture helper |
| util/receipt.py | Copies a captured file and writes its receipt JSON | Shared capture helper |
| util/bexar_cib_scan.sh | Downloads a URL list of PDFs one at a time and logs status/size (Cibolo packet scan) | Suburb council packets (Cibolo) |
| util/bexar_pdftxt.py | Prints page count and text of a PDF (pypdf) | PDF parsing helper |
| util/pdftxt.py | Prints text of a PDF (pypdf) | PDF parsing helper |
| util/pdfgrep.py | Greps PDF pages for a regex (pypdf) | PDF parsing helper |
| util/fb | AWS CLI wrapper for Filebase S3; loads creds from ~/.config/bexar env file, substitutes $BUCKET | Upload helper for all transfers |
