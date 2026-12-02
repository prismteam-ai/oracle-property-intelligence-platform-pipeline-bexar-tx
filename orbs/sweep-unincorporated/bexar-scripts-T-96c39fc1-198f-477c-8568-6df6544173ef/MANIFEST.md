# Bexar scripts from orb T-96c39fc1-198f-477c-8568-6df6544173ef

Track: unincorporated Bexar County permits (Atlas permits group #214). Thread: https://ampcode.com/threads/T-96c39fc1-198f-477c-8568-6df6544173ef

- `unincorporated-bexar/crawl_rest.py`: crawls a whole ArcGIS REST root (folders, services, layers, tables, field names) with 2 workers and writes JSONL. Serves source discovery on maps.bexar.org and the GIS@BEXAR.ORG ArcGIS Online account (services1.arcgis.com/8onVmslF2KXErTHT).
- `unincorporated-bexar/fm_classify.py`: regex rules that classify Bexar County Fire Marshal occupancy notes into building-permit, CO, final-inspection and plan-review events; importable module and CLI for sizing. Serves the Fire Marshal occupancies source (FM_Occupancies_UBC), permits group.
- `unincorporated-bexar/stage_fm.py`: fetches FM_Occupancies_UBC with receipts (URL, UTC time, status, sha256), classifies notes, links each event to exactly one BCAD property (unique exact address in PW/BxCoOpenGov/MapServer/0, else point-in-parcel on Parcels/MapServer/0 agreeing with the address), flags first-permit properties against the County (#215) and permits (#214) property ids, and writes staged JSONL plus summary. Serves the Fire Marshal occupancies source, permits group.
