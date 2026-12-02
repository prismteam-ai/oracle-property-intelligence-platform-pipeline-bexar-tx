# Bexar (48029) gap-mining scripts, Oracle thread T-fc2df72a-1cf4-40bd-b301-9469c3fcea9a
Code only. Paths in scripts assume a scratch dir /tmp/bx (published #197 tables, BCAD/Clerk files from T-01a21a53) and the scripts dir .amp/in/orb-backup/bexar. Filebase credentials only via env (FILEBASE_ACCESS_KEY, FILEBASE_SECRET_KEY, FILEBASE_BUCKET).

| Path | What it does | Source / data group |
|---|---|---|
| dl.sh | Download a published #197 table part by CID from public IPFS gateways, verify it parses as Parquet | Atlas #197 tables / County |
| gap_sales.py | Load #197 property + sales_history into DuckDB; build the no-sale property list | #197 tables / Sales |
| classify.py | Classify no-sale properties by legal-description rules (MH/park, common area/ROW, new plat, split, plain) | #197 tables / Sales |
| bcad_fetch.py | Polite BCAD fetcher (1 worker, backoff on 429/403/503): property-detail-data 2026 + property-deed-history | BCAD hgo.harrisgovern.com / Sales, Tax |
| summ.py | Summarize sampled BCAD detail records (owner, use, state codes, exemptions, deeds); masks confidential owners | BCAD / Sales |
| s1tab.py | Tabulate the BCAD sample by gap class (exempt, OV65, UDI, created year, MH type) | BCAD / Sales |
| probe204.py | For BCAD 204 IDs, fetch taxing-jurisdiction rows 2026/2027 (values only) to tell suppressed from retired | BCAD / County, Tax |
| bcad_owner.py | BCAD detail fetch, owner name + ConfidentialFlag + type only, <=2 workers with backoff; resumable JSONL | BCAD / Sales (confidentiality check, owner corroboration) |
| pdftxt.py | Extract text from the BCAD 2026 Certified Totals PDF | BCAD Certified Totals / County denominator |
| leverA.py | Load Clerk join rows and no-sale parquet; find instrument numbers cited in legal text | Clerk index / Sales (Lever A) |
| leverA2.py | Classify cited instruments by role (remains/split/combine) and link status | Clerk index / Sales (Lever A, dropped) |
| reviewA.py | 20-row hand-review sheet for Lever A using BCAD detail + deed history | BCAD / Sales (Lever A) |
| undated.py | Classify undated-only sales by BCAD deed index (instrument vs pre-2000 volume/page) | BCAD deed index / Sales |
| tdhca_dl.py | TDHCA MH ownership download via public form (count -> wait -> prepare -> zip), 6-month sale-date windows, 1 worker | TDHCA mhweb / Sales (MH) |
| mh_match.py | Match no-sale properties to TDHCA records by exact HUD label cited by exactly one #197 property; address fallback (diagnostic) | TDHCA / Sales (MH) |
| mh_review.py | Evaluate MH hits (situs vs TDHCA location) and draw a 20-row review sample | TDHCA / Sales (MH) |
| mh_agree.py | Owner agreement between current BCAD owner and TDHCA buyer on MH hits | TDHCA + BCAD / Sales (MH) |
| legal_keys.py | Parse BCAD legals into (NCB/CB, number, block, lot) and (subdivision, block, lot) keys; uniqueness index | #197 tables / Sales (Clerk levers) |
| clerk_legal_join.py | Offline join of Clerk results-page tarball to #197 by unique legal key, with instrument-linked holdout | Clerk publicsearch pages / Sales |
| clerk_agree.py | Grantee/grantor vs current BCAD owner agreement for legal-join hits; review sheet | Clerk + BCAD / Sales |
| clerk_accept.py | Acceptance rule (name-corroborated, no PUBLIC dedications) and staging of sales_clerk_legal.jsonl; 20-row review | Clerk + BCAD / Sales |
| grantee_index.py | Index Clerk deed legals by normalized subdivision for target new-plat subdivisions | Clerk publicsearch pages / Sales (grantee lever) |
| grantee_match.py | Match new-plat lots by subdivision+block+lot and owner named as grantee (UDI-family aware); also runs the holdout | Clerk + BCAD owners / Sales (grantee lever) |
| grantee_diag.py | Diagnose why lots with a deed for their exact lot did not match | Clerk + BCAD / Sales (grantee lever) |
| fb_get.py | Read-only GET of an object from Filebase S3 (credentials from env) | Filebase transfer/ / Clerk pages |
| pw/cap.mjs | Clerk results-page capture with the approved browser profile, one page per context (blocked: interactive challenge from this egress; not used for data) | Clerk publicsearch / Sales |
| pw/probe.mjs | Probe whether the Clerk Cloudflare challenge clears with the approved profile; saves a screenshot | Clerk publicsearch / source access |
| pw/package.json, pw/package-lock.json | Playwright 1.52 dependency for pw/*.mjs | tooling |
