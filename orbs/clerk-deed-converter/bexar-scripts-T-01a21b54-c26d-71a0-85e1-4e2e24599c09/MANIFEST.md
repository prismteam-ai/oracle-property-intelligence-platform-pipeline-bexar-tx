# Bexar scripts from orb thread T-01a21b54-c26d-71a0-85e1-4e2e24599c09

Code only (no data, outputs or secrets). Filebase credentials are read from ~/.config/bexar/filebase.env
(FILEBASE_ACCESS_KEY, FILEBASE_SECRET_KEY, FILEBASE_BUCKET), never embedded. Python runs with pyarrow, shapely,
pyshp, jsonschema, numpy.

| Path | What it does | Source / data group |
|---|---|---|
| bexar-convert/tracks/clerk/run | Full-scale Clerk deed track runner: builds inputs, joins Clerk rows to BCAD deed history, converts per property with the pilot handler, validates, reports | Bexar County Clerk deeds / County |
| bexar-convert/tracks/clerk/README.md | Track usage, outputs and link rule pointer | Clerk deeds / County |
| bexar-convert/tracks/clerk/lib/bcad_deed_index.py | Extracts property-deed-history from BCAD capture zips into a prop_id → deed rows index with source requests | BCAD deed history / County |
| bexar-convert/tracks/clerk/lib/merge_deed_index.py | Merges the per-capture deed indexes (orb + laptop parts) into one | BCAD deed history / County |
| bexar-convert/tracks/clerk/lib/bcad_seed_index.py | Indexes BCAD Seed (parcel/address) inputs per prop_id | BCAD / Seed |
| bexar-convert/tracks/clerk/lib/clerk_profile.py | Profiles the Clerk capture (days, pages, rows, fields) | Clerk deeds |
| bexar-convert/tracks/clerk/lib/join.py | Link rule: Clerk deed → BCAD property only via BCAD deed history (instrument number, or volume/page for old deeds) | Clerk deeds / County |
| bexar-convert/tracks/clerk/lib/build_inputs.py | Writes per-property converter inputs (Clerk rows + BCAD seed) | Clerk deeds / County + Seed |
| bexar-convert/tracks/clerk/lib/report.py | Builds clerk-report.json: link counts, unlinked reasons, unmatched BCAD deeds, validation, spot check, merge expectations | Clerk deeds / County |
| bexar-convert/vendor/merge/README.md | Documents the County merge (Clerk deed replaces BCAD's) | County merge |
| bexar-convert/vendor/merge/test_merge_county.py | Tests for the County merge rules | County merge |
| config/bexar-sources.yaml | Bexar county config: sources, deeds/clerk link rule, merge.rule with expected counts, permits | All groups (config) |
| ops/fb.sh | aws s3 wrapper for Filebase (endpoint/region; credentials from env file) | Transfer |
| ops/fetch.sh | Resumable, sha256-verified download of a Filebase object via presigned URL | Transfer |
| ops/check_links.py | Analysis of Clerk↔BCAD link outcomes by reason and recording month | Clerk deeds / County |
| state-permits/lib/match.py | Session address matcher (street number + name key), copied unchanged from the session | Linking (shared) |
| state-permits/lib/linkcore.py | Shared linking: situs address link with ZIP/route/directional guards, point-in-parcel, name tokens, per-source summary | Linking (shared) / Property Improvement |
| state-permits/lib/parcels.py | Builds parcel_index.parquet: prop_id, property_cid, polygon, jurisdiction, has-published-permit | Published County tables / Property Improvement |
| state-permits/lib/bcad_names.py | Extracts BCAD owner/deed names per property for precision checks | BCAD / precision |
| state-permits/lib/link.py | Eligibility, linking and precision for TCEQ TXR15/EAPP, TDLR TABS and other state sources | State permits / Property Improvement |
| state-permits/lib/rrc_pst.py | Measures RRC drilling permits (daf804 + well layer) and TCEQ PST (PARIS extracts + GIS) | RRC, TCEQ PST / Property Improvement |
| state-permits/lib/fcc_asr.py | Measures FCC antenna structure registrations (excluded by owner) | FCC ASR / Property Improvement (excluded) |
| state-permits/lib/tgr_wells.py | Measures Trinity Glen Rose GCD well drilling/plugging permits, TWDB overlap | TGR GCD / Property Improvement |
| state-permits/lib/stage_rrc_pst.py | Stages PST, RRC WellPermit, TGR WellPermit (and excluded FCC) as validated property_improvement records | Property Improvement |
