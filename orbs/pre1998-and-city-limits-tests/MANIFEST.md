# Bexar scripts from orb T-01a22c6d-8a8d-7721-861c-c87954992a74 (Tests 3b and 4, 2026-11-30)

Run order: common/fetch_atlas_inputs.sh, then common/build_props.py, then the test3b/ or test4/ scripts. Data paths are under /home/user/bexar and the orb's .amp/in/. part5.txt and sa-legacy-unlinked.csv.gz come from builder thread T-01a21a84-14a0-7395-a057-3f6eebe9e7b0. No data is included.

- `scripts/common/fetch_atlas_inputs.sh`: downloads the public Atlas parquet inputs from IPFS (c_parcel, c_property, c_address, pi_parcel). Serves the Atlas #197 County group and #202 property_improvement.
- `scripts/common/build_props.py`: builds the DuckDB `props` table (BCAD prop, year built, type, legal description, maps.bexar situs city/zip, in202/inp5 permit flags) and prints the no-permit SF gap counts (93,251 / 59,748 / 15,933). Serves BCAD County #197 plus #202 and part-5 linkage.
- `scripts/common/requirements.txt`: Python dependencies for the scripts (duckdb, pyarrow, shapely, requests).
- `scripts/test3b/t3b_sample.py`: deterministic hash sample of 20 pre-1998 no-permit SF homes with SA situs. Serves Test 3b.
- `scripts/test3b/t3b_make_list.py`: splits the sampled situs addresses into portal search fields (Street # / Pre Dir / Street Name). Serves Test 3b, SA legacy permit portal.
- `scripts/test3b/portal_query.sh`: runs one address search on legacypermitdataportal.sanantonio.gov through agent-browser (Blazor form) and saves a screenshot plus grid JSON. Also used for the date-range controls. Serves the SA legacy permit portal.
- `scripts/test3b/run_t3b.sh`: single-worker loop over the 20 addresses, about 28 s per lookup, no id-walking. Serves the SA legacy permit portal.
- `scripts/test3b/t3b_summarize.py`: reports the row count and earliest permit date per lookup. Serves Test 3b analysis.
- `scripts/test4/fetch_cosa_limits.sh`: downloads COSA's city-limits polygon (ArcGIS COSABoundary/FeatureServer/1). Serves COSA GIS.
- `scripts/test4/t4_fetch.py`: fetches BxCoMAT parcel centroids and jurisdiction for the 75,681 no-permit SF homes built 1998 or later with an SA postal address, in batches of 400 with 1 s pauses. Serves Bexar County BxCoMAT (maps.bexar.org).
- `scripts/test4/t4_overlay.py`: point-in-polygon overlay of the centroids on the city limits, with counts by band, zip and jurisdiction. Exports the per-parcel CSV. Serves Test 4 analysis.
- `scripts/test4/t4_match_sa_unlinked.py`: matches the in-city homes against the unlinked SA legacy permit rows on street number plus normalized street name. Serves SA legacy permits linkage, Test 4.
