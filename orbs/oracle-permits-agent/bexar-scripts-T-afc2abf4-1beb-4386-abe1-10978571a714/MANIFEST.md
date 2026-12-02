# Bexar County (48029) scripts from Oracle thread T-afc2abf4-1beb-4386-abe1-10978571a714

Code only. Paths are relative to the bundle root. Most scripts expect the scratch layout /tmp/bexar (DuckDB /tmp/bexar/bx.duckdb with table `props` built from Atlas #202 parcel/property tables plus part 5 flags).

| Path | What it does | Source / data group |
|---|---|---|
| bexar/addrmatch.py | Address normalisation and unique BCAD situs matching helpers (number + street core, suffix, zip) | Shared linker for Permits (OSSF, Fair Oaks Ranch, OSSF delta) |
| bexar/parse_for.py | Parses Fair Oaks Ranch "PROJECT MASTER REPORT" PDFs into JSONL permit rows | bexar-fair-oaks-ranch (Permits) |
| bexar/link_for.py | Links Fair Oaks Ranch permits to BCAD situs (zip 78015/78006 only) | bexar-fair-oaks-ranch (Permits) |
| bexar/link_for_strict2.py | Second-pass strict Fair Oaks Ranch matcher (canonical street, exact number, single street) | bexar-fair-oaks-ranch (Permits) |
| bexar/stage_for.py | Stages linked Fair Oaks Ranch permits as property_improvement records | bexar-fair-oaks-ranch (Permits) |
| bexar/stage_ossf.py | Stages GovPilot OSSF septic permits linked to BCAD prop_ids as property_improvement records | bexar-county-ossf-govpilot (Permits) |
| bexar/stage_bsb.py | Stages COSA Building Standards Board orders (BSB_Orders) as CodeViolation records with PropID + address agreement checks | bexar-cosa-agol BSB_Orders (code cases; candidate only) |
| gaps/ossf/link_delta.py | Links OSSF layer 308 rows that are new since the 2026-11-28 snapshot, same rules as the first run | bexar-county-ossf-govpilot (Permits, 2026-12-02 delta) |
| gaps/ossf/stage_delta.py | Stages the OSSF delta (stage_ossf.py pointed at the delta links and snapshot) | bexar-county-ossf-govpilot (Permits, 2026-12-02 delta) |
| bxco_new.py | Pages the maps.bexar.org PW/BxCoOpenGov layer for new (1.4M+) PropIDs and compares them with BCAD | bexar-unincorporated (County OpenGov check) |
| bexar2/cdx.sh | Wayback CDX scan of Bexar city websites for permit-like documents, one request at a time | Suburb permit discovery (Wayback) |
| bexar2/cdx2.sh | Second Wayback CDX pass over corrected city domains | Suburb permit discovery (Wayback) |
| bexar2/cdxfilter.sh | Filters a CDX dump to permit-like captured documents | Suburb permit discovery (Wayback) |
| bexar2/ocr.py | OCRs a scanned PDF page by page with tesseract | Council packets / permit reports (Kirby, others) |
| gaps/bh/fetch.sh | Fetches bhtx.gov documents with redirect resolution and 2.5 s pacing | bexar-balcones-heights-packets (month-gap check) |
| gaps/bh/ocrscan.py | Text layer or tesseract per page for packet PDFs | bexar-balcones-heights-packets (month-gap check) |
| gaps/cosa/meta.py | Paced GET helper and base URL for the COSA ArcGIS Online services | bexar-cosa-agol (month-gap check) |
| gaps/cosa/dump.py | Dumps all rows of a COSA ArcGIS layer by OID paging | bexar-cosa-agol (month-gap check) |
| gaps/cosa/hist.py | Month histogram of date fields in a dumped layer against the missing months | bexar-cosa-agol (month-gap check) |
| gaps/swq/hist.py | Month histogram of SWQ_Permits date fields, split parcel vs subdivision level | bexar-county-swq (month-gap check) |
| gaps/state/pst_months.py | Counts Bexar TCEQ PST installs per month in the target window | bexar-tceq-pst (month-gap check) |
| pdftxt.py | Extracts PDF text with PyMuPDF and reports pages matching a pattern | Council packets / permit reports |
| pdf.py | Minimal pypdf text dump | Council packets / permit reports |
| txt.py | HTML-to-text helper for city pages | Suburb permit discovery |
