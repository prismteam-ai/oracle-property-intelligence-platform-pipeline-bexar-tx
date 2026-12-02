# Bexar scripts from orb thread T-01a22d06-260c-7251-bffd-358437f3dd05

Source: City of Lytle, TX CivicGov 4.0 Citizen Portal (civicgov4.com/tx_lytle), Bexar property_improvement part 7, prefix LYTLE-CG.
Run order: harvest.py <data_dir>, then parse.py <data_dir>, then bexar_filter.py <dir with data/ and the two Bexar parcel JSONs>.

- `lytle-civicgov/harvest.py`: harvests the public permits/admin list (all pages) and every permits/view page, one worker, 1-2 s pacing, resumable; saves raw HTML and writes a receipts.jsonl line per request (url, time, status, sha256). Source: Lytle CivicGov / LYTLE-CG.
- `lytle-civicgov/parse.py`: parses saved permit pages into permits_all.csv, attaching source_url, fetched_at, sha256 and raw_file from the receipts. Source: Lytle CivicGov / LYTLE-CG.
- `lytle-civicgov/bexar_filter.py`: keeps building permits (drops sign, tree removal and similar), assigns source_record_id LYTLE-CG-<id>, and pre-links rows to Bexar BCAD PropIDs by parcel id plus street or unique address, using parcels from maps.bexar.org Parcels/0 (situs zip 78052 and parcels inside the LocalJurisdictions/0 Lytle polygon); writes permits_building.csv. Source: Lytle CivicGov / LYTLE-CG, Bexar linking.
