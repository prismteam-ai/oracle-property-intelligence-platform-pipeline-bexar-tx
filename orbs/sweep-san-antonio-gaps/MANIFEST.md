# Bexar scripts from thread T-01a22b48-5bf2-7143-b6bf-344572af8bba

San Antonio permit-source search: relinking the unlinked SA legacy (Hansen 1998–2020) permits to BCAD properties, plus Bexar County SWQ permits. Python 3.13, run from a venv with duckdb, pyarrow and shapely. Inputs: Atlas County tables (#215) and permits tables (#214) from IPFS, downloaded as parquet into /home/user/sa/atlas; the builder's sa-legacy-unlinked.csv.gz in /home/user/sa/builder. Outputs go to /home/user/sa/stage.

Run order: catalog_crawl.sh, dl_ap.py, build_index.py, classify.py, relink_renames.py, relink_pip.py, pip_relink.py, swq_pip.py.

- `catalog_crawl.sh`: downloads the COSA CKAN and ArcGIS org catalogs, the SAWS org catalog, SAFD fire inspections, the Legistar street-name-change matters and the Bexar SWQ permit pages (with receipts). Sources: data.sanantonio.gov, ArcGIS orgs g1fRTDLeMgspWrYp and g7IVOf0Gf9OkqkzV, webapi.legistar.com/v1/sanantonio, maps.bexar.org PW/SWQ_Permits. Collected from interactive one-line commands.
- `norm.py`: shared USPS Pub 28 street normalization and BCAD situs parsing. Used by every linker.
- `dl_ap.py`: harvests the full Bexar County address-point layer (921,772 points, 2 workers) with receipts. Source: BexarCountyAPs041626/FeatureServer/0.
- `build_index.py`: builds the BCAD situs index (number, street, zip → property_cid) from Atlas County tables, using maps.bexar.org situs rows only, plus the set of properties that already have permits in #214. Data groups: County #215, permits #214.
- `classify.py`: analysis. Splits the builder's unmatched legacy rows into street absent from BCAD, street present in another zip, or street present with the house number missing. Source: SA legacy Hansen export.
- `relink_renames.py`: linker. Relinks legacy rows through official COSA street-name-change ordinances (Legistar), applying them only to permits issued before the ordinance and requiring a unique exact address. Output: sa_legacy_rename_relinks.jsonl. Sources: SA legacy export plus Legistar.
- `relink_pip.py`: linker. Point-in-parcel fallback for renamed-street rows via live address-point and parcel queries (with receipts). It linked 0 rows and was superseded by pip_relink.py. Sources: Legistar, Bexar address points, maps.bexar.org Parcels.
- `pip_relink.py`: linker. Relinks unmatched legacy rows through the harvested address points, Atlas parcel polygons and a situs agreement check, writing class A (same number and street) and class B (same street) files. Outputs: sa_legacy_pip_relinks_class{A,B}.jsonl. Sources: SA legacy export, Bexar address points, County #215 geometry.
- `swq_link.py`: first SWQ linker, which assumed polygon geometry. The layer turned out to hold points, so it linked 0 rows and was superseded by swq_pip.py. Source: Bexar SWQ permits.
- `swq_pip.py`: linker. Links Bexar County stormwater-quality construction permits when the permit point falls in one parcel and the site address in PROJECT_NAME matches the parcel's situs. Output: bexar_swq_permits_linked.jsonl. Source: maps.bexar.org PW/SWQ_Permits.
- `MANIFEST.md`: this file.
