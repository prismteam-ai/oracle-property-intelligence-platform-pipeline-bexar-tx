# Bexar scripts from orb thread T-01a219ef-7109-74e7-9516-5f722d5aab9d

Code only (no data, receipts, outputs, venvs or secrets). Credentials come from env vars (FILEBASE_ACCESS_KEY, FILEBASE_SECRET_KEY, FILEBASE_BUCKET). Paths such as /home/user/workspace/pw/node_modules (playwright) and the chrome-headless-shell location are orb-specific. Laptop scripts this orb only ran unchanged (lpdp-capture.mjs, full_capture.py, xlsx_rows.py, aca-run.mjs, aca-day.mjs, buildsa_estimate.py) are not included.

## common
- common/s3get.py — Filebase S3 get/put helper (boto3, env credentials, adaptive retries); used for every transfer/ upload. All groups.

## sa-lpdp — San Antonio Legacy Permit Data Portal (property_improvement, SA legacy)
- sa-lpdp/profile.mjs — approved browser profile; only the createRequire path changed for the orb. LPDP capture.
- sa-lpdp/diag.mjs — diagnostic: runs the export Search and samples page state for 180 s. Found the missing-pager stall.
- sa-lpdp/diag2.mjs — diagnostic: also logs Blazor websocket frames and the blazor-error-ui state. LPDP.
- sa-lpdp/diag3.mjs — diagnostic: dumps grid rows / pager / spinner state after Search. LPDP.

## suburbs-triage — Bexar suburban-city permit source triage (property_improvement, suburbs)
- suburbs-triage/brief.txt — subagent brief used for the 9-city bulk-source triage (rules, receipts, verdict format).
- suburbs-triage/somerset_pw.js — headless render of Somerset Wix agendas page, logs API calls. Somerset.
- suburbs-triage/st_hedwig_links.js — headless render of a St. Hedwig Revize page and list its document links. St. Hedwig.
- suburbs-triage/von_ormy_click.js — headless Munibit page render logging /api/ responses. Von Ormy.
- suburbs-triage/von_ormy_render.js — headless render of Von Ormy pages to text. Von Ormy.

## suburbs-balcones-heights — Balcones Heights council-packet permit lists (iWorQ/Cloudpermit)
- suburbs-balcones-heights/links.py — parse council agenda year pages into packet PDF links.
- suburbs-balcones-heights/dl.py — polite sequential packet downloader writing receipts.
- suburbs-balcones-heights/scan.py — find permit-list pages in packets.
- suburbs-balcones-heights/show.py — print page text (plain/layout) for inspection.
- suburbs-balcones-heights/frag.py — dump positioned text fragments of a page (column debugging).
- suburbs-balcones-heights/extract.py — extract permit rows (iWorQ and Cloudpermit layouts) to CSV.
- suburbs-balcones-heights/build.py — build packets/index.json (month, pages, row counts).
- suburbs-balcones-heights/bh_iworq.js — headless check of the retired iWorQ portal. Balcones Heights.

## suburbs-china-grove — China Grove staff/mayor report permit tables
- suburbs-china-grove/cg_fetch.sh — fetch filesusr.com report PDFs by file ID, one at a time, with receipts.
- suburbs-china-grove/cg_find.py — locate the "<Month> Permits" page and extract its table image.
- suburbs-china-grove/cg_png.py — write extracted raw image streams as PNG (no Pillow) for transcription.
- suburbs-china-grove/render.py — pypdfium2 page-text scan for the permits slide.

## suburbs-link — link suburb permits to BCAD property IDs and #199/#202
- suburbs-link/link_props.py — address -> BCAD prop ID via County group situs; ambiguity handling; check vs #199 property table. BH and CG.
- suburbs-link/dedupe_bh.py — early BH permit-number dedupe vs #199 (superseded by link_props.py).
- suburbs-link/first_permit_cg.py — early CG address match vs #199 (superseded by link_props.py).

## suburbs-handoff — part 4 transfer packages for BH/CG
- suburbs-handoff/bhcg.py — build links.csv/property_ids.csv for bexar-suburbs-bh-cg.tgz.
- suburbs-handoff/bhcat.py — BH link rows with category and non_construction_hint.
- suburbs-handoff/bhtext.py — attach packet text lines per permit number.
- suburbs-handoff/bhfix.py — recover Cloudpermit categories from packet text; final hint.
- suburbs-handoff/prov.py — packet_provenance.csv (receipt fields, sha re-verified) and CG descriptions.
- suburbs-handoff/README-bh-categories.txt — README shipped in bexar-bh-categories.tgz.
- suburbs-handoff/README-provenance.txt — README shipped in bexar-bh-cg-provenance.tgz.

## sa-row — San Antonio right-of-way permits (part 4)
- sa-row/filter.py — issued, non-utility driveway/sidewalk/service-connection filter (primary set).
- sa-row/filter_b.py — variant keeping utility per-property work (not used by part 4).
- sa-row/all_issued.py — all issued permits, no work filter (Oracle comparison).
- sa-row/prep.py — map LOCATION/RECORD_ID to address/permit_number columns.
- sa-row/pip.py — point-in-parcel of X/Y against County group parcel polygons (shapely STRtree).
- sa-row/addr_link.py — memory-light address link + combine with point-in-parcel; links.csv, first-permit IDs vs #199.

## buildsa — BuildSA (Accela COSA) hole and pre-2020 capture (part 5)
- buildsa/profile.mjs — approved browser profile; only the createRequire path changed for the orb.
- buildsa/hole.sh — supervisor: aca-run.mjs for Building 2022-10..11 week windows at laptop pacing.
- buildsa/pre2020.sh — idempotent supervisor: Building 2020-10 back to 1998, newest first; stops on refusal.
- buildsa/package_pre2020.sh — cumulative pre-2020 tar, links vs #202, upload to transfer/.
- buildsa/link_buildsa.py — link BuildSA CSV rows (buildsa_estimate.py key/filters) to BCAD IDs; first-permit vs #202, plus garage-sale/CO exclusion.
- buildsa/README-hole.txt — README shipped in the hole tar.
