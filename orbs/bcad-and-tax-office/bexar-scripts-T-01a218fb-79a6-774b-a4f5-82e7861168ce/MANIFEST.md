# Bexar County, TX scripts from orb thread T-01a218fb-79a6-774b-a4f5-82e7861168ce

This is code only: no data, outputs or secrets. Filebase credentials come from the environment
(FILEBASE_ACCESS_KEY, FILEBASE_SECRET_KEY, FILEBASE_BUCKET). Many scripts still carry this orb's absolute paths
(/home/user/bexar-bcad/..., /home/user/workspace/...) as default inputs; `legal-relink-resume/` is the
portable version, which takes `--base-dir`.

Left out on purpose:
- Copies this orb received but didn't change: the laptop's BCAD `capture.py` and its original `capture_http.py`,
  and the #188 SA-permits builder (`sa188-build.py` = tracks/sa-permits/build, `sa188-build-prepared.py`).
  Those live in the laptop's oracle-bexar-bcad / oracle-bexar-convert repos.
- An older test copy of batcher.py.

Format: `path` — what it does — source / data group

## bcad-capture/ (BCAD 2026 account capture on the orb; orb tag "orb")
- `bcad-capture/capture_http.py` — the laptop's keep-alive BCAD HGO collector, changed here to retry an HTTP 204 (retired ID) on the same worker after 10 s instead of pausing the whole run — BCAD (bcad.org HGO API) / County property group
- `bcad-capture/run-capture.sh` — supervisor loop: restarts capture_http.py (24–32 adaptive workers) until data/DONE — BCAD / County
- `bcad-capture/batcher.py` — packs captured zips into ≤60 MB hand-off batch tars with a ledger and STATUS.json; writes DONE — BCAD / County
- `bcad-capture/pusher.py` — uploads finished batch tars in order to presigned PUT URLs (URLs never logged) — BCAD / County

## bcad-missing/ (BCAD IDs outside the account list)
- `bcad-missing/probe_missing.py` — probes candidate BCAD prop_ids with the collector's lookup and records the 2026 status (200/204/500) — BCAD / County (retired-ID and missing-account check)
- `bcad-missing/capture_hits.py` — builds hits.csv from the probe's Real/Mobile Home 2026 rows and captures them — BCAD / County
- `bcad-missing/capture_probe_found.py` — runs capture_http.py for accounts found by the ID probe — BCAD / County
- `bcad-missing/row_from_detail.py` — builds an accounts.csv row (advanced-search export columns) from a BCAD 2026 detail — BCAD / County
- `bcad-missing/run-missing.sh` — supervisor: probe every candidate (resumable), then capture the hits — BCAD / County
- `bcad-missing/bcad-keepalive.ts` — Amp plugin that keeps the orb awake until the probe writes DONE or STOPPED — ops

## legal-relink-resume/ (SA legacy permit to BCAD legal-description relink, portable resume kit)
- `legal-relink-resume/README.md` — setup, resume command, rules and gates — SA Legacy Permit Data Portal / Permits (part 5)
- `legal-relink-resume/scripts/pull.py` — resumable Playwright pull of each permit's Related Parcel legal description (2 workers, backoff, stop on block) — SA Legacy Permit Data Portal / Permits
- `legal-relink-resume/scripts/rec_js.txt` — in-page routine: open a permit, then Site/Property, then each Related Parcel's Legal tab — SA Legacy Permit Data Portal / Permits
- `legal-relink-resume/scripts/analyze.py` — scores links (one-to-one whole-lot NCB/BLK/LOT, situs street must match the permit street, holdout, first permits vs #202 + part 5); `--stage` writes the links — Permits
- `legal-relink-resume/scripts/legal_norm.py` — normalizes a legal description to "NCB n BLK b LOT l", or None for anything that isn't a single whole lot — Permits / BCAD legal
- `legal-relink-resume/scripts/addr.py` — USPS Pub 28 suffix and directional tables and the #188 address keys — Permits

## permits-estimates/
- `permits-estimates/est.py` — quick estimate of how many unlinked SA permits a normalized street+zip match to BCAD situs would link — SA permits / Permits
- `permits-estimates/est2.py` — the same estimate with suffix-less ("bare") street keys — SA permits / Permits

## orb-tools/ (one-off analysis, linkers, staging and transfer scripts)
- `orb-tools/bench.py` — Tax Office levy-page feasibility benchmark: N concurrent keep-alive GETs, latency and status counts — Bexar Tax Office (acttax jurisdictiondetail) / Tax
- `orb-tools/bcad/measure.py` — runs capture_http.py at N workers and reports throughput stats — BCAD / County
- `orb-tools/candidates.py` — candidate missing BCAD prop_ids (gaps between the min and max captured ID) — BCAD / County
- `orb-tools/pack_bcad_orb.py` — packs the orb's BCAD capture zips into ~100 MB tars for transfer — BCAD / County
- `orb-tools/upload_bcad_orb.sh` — uploads the bcad-orb tars to Filebase, verifies sizes, writes MANIFEST last — BCAD / County (transfer)
- `orb-tools/dl_laptop.sh` — downloads missing or incomplete bcad-laptop parts from Filebase — BCAD / County (transfer)
- `orb-tools/bexar100/reconcile.py` — reconciles captured Real/MH 2026 accounts against the 2026 certified totals — BCAD / County (100% check)
- `orb-tools/bexar100/scan_captures.py` — scans capture zips for per-property state categories and values — BCAD / County
- `orb-tools/bexar100/taxoffice_check.py` — checks Tax Office jurisdiction detail per CAN (2026 row, levy, latest year) — Bexar Tax Office / Tax
- `orb-tools/layers/capture.py` — fetches a public ArcGIS layer with a receipt (url, http, bytes, sha256) per request — City of San Antonio open data / Permits
- `orb-tools/gap_extract.py` — gap map extract: one TSV row per BCAD capture zip (2026 detail) — BCAD / Permits coverage gap
- `orb-tools/gap_fetch_idx.sh` — fetches #199 CountyIndex shards from the Filebase IPFS gateway (1 worker, receipts) — Atlas #199 / Permits coverage
- `orb-tools/gap_table.py` — gap table: BCAD properties not in #199's permit group, by jurisdiction × class × year-built band — Permits coverage
- `orb-tools/demo_prec.py` — precision of the SA DemolitionLocations layer's point-to-parcel PropIDs — COSA demolition layer / Permits
- `orb-tools/etj_xy.py` — locates SA open-data permits by X/Y in BCAD parcels (ETJ and hidden accounts) — COSA open data / Permits
- `orb-tools/stage_coverage.py` — stages first-permit links for Bexar coverage (staging only) — Permits (part 4/5 staging)
- `orb-tools/retired_relink.py` — relinks permits whose source parcel ID is retired or split to the current BCAD parcel — Permits (retired relink, part 5)
- `orb-tools/retired_primary.py` — keeps retired-ID relinks whose address equals the new parcel's primary situs — Permits (retired relink)
- `orb-tools/retired196.py` — #196 dropped-as-retired accounts: relink to one current parcel by point and address — Permits (#196)
- `orb-tools/restore196.py` — #196 dropped accounts: point-in-parcel check per permit (decided out; kept for the record) — Permits (#196)
- `orb-tools/sa/addr.py` — #188 address keys and USPS tables, shared by the SA rule scripts — SA legacy permits / Permits
- `orb-tools/sa/extract_rows.py` — reads the SA legacy capture exactly as the #188 build does (receipt sha256 checked) — SA Legacy Permit Data Portal / Permits
- `orb-tools/sa/link188.py` — applies the #188 rules to every in-scope row (basis, reason, candidates) — SA legacy permits
- `orb-tools/sa/variants.py` — tries normalizer variants against the #188 counts — SA legacy permits
- `orb-tools/sa/prep.py` — shared read-only inputs for the candidate rules and the precision check — SA legacy permits
- `orb-tools/sa/rules.py` — candidate rules for #188-unmatched rows (each needs exactly one property) — SA legacy permits
- `orb-tools/sa/rules_d.py` — rule (d): resolves #188-ambiguous rows to one candidate — SA legacy permits
- `orb-tools/sa/rule_a.py` — rule (a): COSA address points plus point-in-parcel — SA legacy permits / COSA address points
- `orb-tools/sa/rule_e.py` — rule (e): canonical highway names — SA legacy permits
- `orb-tools/sa/rule_f.py` — rule (f): resolves ambiguous rows when only one candidate is a real parcel — SA legacy permits
- `orb-tools/sa/rule_l.py` — rule (l): permits without a street number — SA legacy permits
- `orb-tools/sa/rule_r.py` — rule (r): address ranges per property and street — SA legacy permits
- `orb-tools/sa/rule_u.py` — rule (u): rows never linked by any earlier rule — SA legacy permits
- `orb-tools/sa/classify.py` — classifies a random sample of #188-unmatched rows by failure reason — SA legacy permits
- `orb-tools/sa/classify_left.py` — classifies every still-unlinked SA legacy permit into one bucket — SA legacy permits
- `orb-tools/sa/precision.py` — owner-name precision check (the #188 method) — SA legacy permits
- `orb-tools/sa/cand_info.py` — unit, legal, use code and values for candidate PIDs, from BCAD captures — SA legacy permits / BCAD
- `orb-tools/sa/check_geo.py` — geometry precision check for COMMER links via COSA address points — SA legacy permits
- `orb-tools/sa/check_e_geo.py` — independent geometry check of rule (e) highway links — SA legacy permits
- `orb-tools/sa/alias.py` — street aliases from Hansen ParcelKeys plus token and number-range matching (token+range set) — SA legacy permits (part 5)
- `orb-tools/sa/fetch_parcelkeys.py` — COSA ParcelKey to BCADParcelID lookup in the public 311_OneView parcel layer — COSA ArcGIS / SA legacy permits
- `orb-tools/sa/fetch_arcgis.py` — pages a public ArcGIS FeatureServer layer by OBJECTID ranges — COSA / BCAD_Parcels ArcGIS
- `orb-tools/sa/pip_all.py` — places every live COSA address point in BCAD_Parcels (streaming, grid index) — COSA address points / BCAD parcels
- `orb-tools/sa/geo.py` — geometry bridge: permit address to COSA address point(s) to today's BCAD parcel (geo set) — SA legacy permits (part 5)
- `orb-tools/sa/geo_review.py` — per-bucket review samples for geo.py links — SA legacy permits
- `orb-tools/sa/export_rule.py` — exports one rule's links as gzipped JSONL — SA legacy permits
- `orb-tools/sa/export_c.py` — exports rule (c) no-zip links — SA legacy permits
- `orb-tools/sa/export_commer.py` — exports COMMER-only (c)/(b) links — SA legacy permits
- `orb-tools/sa/export_resid.py` — exports RESID-only links — SA legacy permits
- `orb-tools/sa/export_unmatched.py` — exports SA legacy rows still unmatched after every rule — SA legacy permits
- `orb-tools/sa/buildsa_prep.py` — converts BuildSA 2a unlinked rows to the legacy row shape — BuildSA / Permits
- `orb-tools/sa/buildsa_baseline.py` — proxy for BuildSA's own rule 1+2 links (precision baseline) — BuildSA / Permits
- `orb-tools/sa/buildsa_rules.py` — makes BuildSA 2a rule links disjoint and checks each rule's precision — BuildSA / Permits
- `orb-tools/sa/buildsa_xy.py` — rule opendata-xy: BuildSA 2a unlinked permits joined to SA open-data X/Y — BuildSA / COSA open data
- `orb-tools/sa/xy_vs_base.py` — independent check of the open-data X/Y against address-linked permits — COSA open data / Permits
- `orb-tools/sa/xy_owner_diag.py` — diagnoses opendata-xy owner agreement by class, reason and year — COSA open data / Permits
- `orb-tools/sa/legal_extract.py` — extracts Values.LegalDescription from every BCAD 2026 capture zip into an index — BCAD / legal relink
- `orb-tools/sa/legal_norm.py` — legal-description normalizer (source of the copy in legal-relink-resume) — legal relink
- `orb-tools/sa/legal_js.txt` — first in-page routine reading a parcel popup's Legal tab — SA Legacy Permit Data Portal / legal relink
- `orb-tools/sa/rec_js.txt` — full in-page record routine (source of the copy in legal-relink-resume) — SA Legacy Permit Data Portal / legal relink
- `orb-tools/sa/legal_sample.py` — draws the 200-address unmatched sample and 100 holdout permits (seed 188) — legal relink
- `orb-tools/sa/legal_run.py` — 1-worker sample pull via agent-browser, with receipts and stop rules — SA Legacy Permit Data Portal / legal relink
- `orb-tools/sa/legal_analyze.py` — scores the sample (link rate, holdout, first permits) — legal relink
- `orb-tools/sa/legal_full.py` — orb version of the 2-worker full pull (agent-browser); builds the frozen job list — legal relink
- `orb-tools/sa/legal_full_analyze.py` — orb version of analyze.py (with the street-match rule) — legal relink
- `orb-tools/sa/upload.sh` — uploads files to Filebase transfer/<prefix>/ and verifies sha256 by re-download (keys from env) — transfer
- `orb-tools/sa/upload_c.sh` — uploads the rule (c) export and verifies it — transfer
- `orb-tools/sa/dl_ranges.sh` — downloads one Filebase object in parallel 8 MiB ranges with retries — transfer
