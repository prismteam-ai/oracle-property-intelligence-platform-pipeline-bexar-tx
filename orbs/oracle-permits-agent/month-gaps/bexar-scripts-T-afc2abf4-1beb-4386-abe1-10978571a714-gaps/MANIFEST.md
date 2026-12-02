# Bexar County (48029) month-gap scripts from Oracle thread T-afc2abf4-1beb-4386-abe1-10978571a714 (2026-12-02)

Code only. Second bundle; it covers the month-gap check of the 7 low-coverage permit sources. Files marked (also in bundle 1) were already in bexar-scripts-T-afc2abf4-1beb-4386-abe1-10978571a714.tgz and are unchanged. Scripts import the shared matcher from bundle 1 (bexar/addrmatch.py) and expect the scratch DuckDB /tmp/bexar/bx.duckdb (table props) and Atlas parquet in /tmp/bexar/atlas.

| Path | What it does | Source / data group |
|---|---|---|
| gaps/ossf/link_delta.py | Links OSSF layer 308 rows new since the 2026-11-28 snapshot to BCAD (also in bundle 1) | bexar-county-ossf-govpilot (Permits) |
| gaps/ossf/stage_delta.py | Stages the OSSF delta as property_improvement (also in bundle 1) | bexar-county-ossf-govpilot (Permits) |
| gaps/bh/fetch.sh | Fetches a bhtx.gov document through the revize redirect, 2.5 s pacing (also in bundle 1) | bexar-balcones-heights-packets |
| gaps/bh/dlall.sh | Downloads a list of council packets one at a time via fetch.sh | bexar-balcones-heights-packets |
| gaps/bh/ocrall.sh | OCRs every downloaded packet and lists pages with building reports | bexar-balcones-heights-packets |
| gaps/bh/ocrscan.py | Text layer or tesseract per page for packet PDFs (also in bundle 1) | bexar-balcones-heights-packets |
| gaps/bh/rows.py | Prints PDF words grouped into visual lines, for building parsers | bexar-balcones-heights-packets |
| gaps/bh/extract.py | Extracts permit rows from inspection lists and Permit Fee Reports, incl. PDF-portfolio attachments and OCR text | bexar-balcones-heights-packets |
| gaps/cosa/meta.py | Paced GET helper and base URL for COSA ArcGIS Online (also in bundle 1) | bexar-cosa-agol |
| gaps/cosa/dump.py | Dumps all rows of a COSA ArcGIS layer by paging (also in bundle 1) | bexar-cosa-agol |
| gaps/cosa/hist.py | Month histogram of a layer's date fields (also in bundle 1) | bexar-cosa-agol |
| gaps/cosa/search.py | Lists the COSA services directory and runs arcgis.com keyword searches for permit layers | bexar-cosa-agol (discovery) |
| gaps/cosa/propid_eval.py | Tests the city PropID (DemolitionLocations/1) against published Demo_Permits links and lists unpublished permits | bexar-cosa-agol (Demo_Permits relink) |
| gaps/cmp/stage_demo_pst.py | Stages Demo_Permits linked by city PropID + situs agreement, and TCEQ UST installs, as property_improvement with schema validation | bexar-cosa-agol, bexar-tceq-pst |
| gaps/cmp/pst_link.py | Links Bexar UST installs (data.texas.gov jx8f-z4hu) in uncovered months to BCAD by unique number+street with zip agreement | bexar-tceq-pst |
| gaps/cmp/pst_cmp.py | Compares our PST months with the source's install months | bexar-tceq-pst |
| gaps/cmp/rrc_cmp.py | Compares our RRC months with spudded Bexar permits in the RRC Drilling Permit Master | bexar-rrc-wells |
| gaps/state/pst_months.py | Counts Bexar UST installs per month in the window (also in bundle 1) | bexar-tceq-pst |
| gaps/state/rrc_months.py | Counts Bexar drilling permits per month by issue and spud date from daf804 | bexar-rrc-wells |
| gaps/swq/hist.py | Month histogram of SWQ_Permits issue dates, split parcel vs subdivision (also in bundle 1) | bexar-county-swq |
| gaps/swq/lytle_pages.sh | Pages the public Lytle CivicGov permit list one page at a time, 2.2 s pacing, with receipts | bexar-lytle-civicgov |
| gaps/swq/lytle_parse.py | Parses the Lytle list pages into a permit CSV | bexar-lytle-civicgov |
