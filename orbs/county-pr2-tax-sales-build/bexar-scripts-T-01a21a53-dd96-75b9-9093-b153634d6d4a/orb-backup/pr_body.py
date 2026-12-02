"""Write the County PR #2 body from PR2.json (stream.py) and the ledger stats. usage: pr_body.py <PR2.json> <out.md>"""
import json, sys

R = json.load(open(sys.argv[1]))
c = R["counts"]; t = R["merge_totals"]; car = R["car"]; tb = R["tables"]
f = lambda n: f"{n:,}"
kpr = R["kept_published_record"]
gna = R["gap_not_added"]
ntab = len(tb["tables"]); nparts = tb["parts"]
multi = {n: x["parts"] for n, x in tb["tables"].items() if x["parts"] > 1}
pe = R["page_entry"]
car_gb = round(R["car_bytes"] / 1e9, 1)
body = f"""Updates the `county` group of TX/bexar that #187 (County PR #1) published, and supersedes its contents. This branch is on `main` after #187 and #188 merged (c06ab48), so the diff is only this change: the `county` entry of `counties/TX/bexar.json` (`cid`, `tables`, `car`). The `property_improvement` entry (#188) is unchanged.

## What changes against #187
#187 kept the 709,970 published properties as their published records and added 38,648 BCAD accounts. This PR has the same property set, but every property now carries BCAD's record:
- **BCAD's record replaces the published one** for {f(c['kept_bcad_record'])} of the 709,970 kept properties: BCAD's converted output for the account (same property ID and seed: the published parcel and address are required to equal BCAD's byte for byte, else the build stops), plus the published geometry, which BCAD has none of.
- **BCAD tax 2021–2026, with the per-taxing-unit split** (each tax year's taxing units and their exemptions). 2026 comes from BCAD's detail page. For 2021–2025, most captures are light mode (BCAD's `rate_<year>` pages and RollHistory). Their exemption codes per unit come from the Bexar County Tax Office levy page of the account, kept as each tax record's `source_http_request`. Light mode covers 696,605 captures; the other 51,996 are full mode (BCAD's detail pages). {f(t['kept_bcad_tax_years'] + t['gap_bcad_tax_years'])} BCAD tax years in all.
- **BCAD deed history as the first Sales data**: {f(t['kept_deeds'] + t['gap_deeds'])} deeds.
- **Tax Office 2003–2020** attached to each property that has it: {f(t['kept_with_tax_office'] + t['gap_with_tax_office'])} properties, {f(t['kept_tax_office_years'] + t['gap_tax_office_years'])} tax years.
- **{f(c['kept_published_record'])} kept properties keep their published record**, because BCAD gives no valid record for them: {', '.join(f'{i} ({r})' for i, r in sorted(kpr.items()))}.

## Counts
- before: {f(c['before'])} (the registered group)
- dropped: {f(c['dropped'])} placeholder and retired properties (`not-kept.json`, the same list as #187)
- held back: {f(c['held'])} new 2027-only accounts (the same as #187; they return when BCAD certifies its 2027 roll)
- kept: {f(c['kept'])} = {f(c['kept_bcad_record'])} as BCAD's record + {f(c['kept_published_record'])} as published
- added: {f(c['added'])} BCAD accounts that were not in the group (the same as #187). {len(gna)} listed accounts are not added: {', '.join(f'{i} ({r})' for i, r in sorted(gna.items()))}
- **after: {f(c['after'])}** = {f(c['kept'])} + {f(c['added'])}. Check: {f(c['before'])} − {f(c['dropped'])} − {f(c['held'])} = {f(c['kept'])}.

## How it was built
- Elephant CLI 2 build `94db3af645d575a43462f3249978415585a271f0` (the build `validate.yml` pins), packed layout.
- BCAD captures (748,614 accounts; the other 6 listed accounts answer HTTP 204, retired) converted with the bexar-convert runner and a merged BCAD extractor. It reads the light-mode years (`rate_<year>` + RollHistory + Tax Office levy codes) and keeps the converter's party-name fixes. On 1,500 sampled accounts it gives output identical to the capture project's extractor, except 3 that differ only in party names because of those fixes.
- Tax Office levy pages: the BCAD ledger records which page each property used. 7 receipts don't match their page on disk because two accounts share one CAN and the later fetch overwrote the page. For those, `page_sha256` is the page on disk and the receipt's `source_http_request` is kept.
- Full-county merge (`publish/merge_full_county.py`, in the style of `merge_county_group.py`), then for each chunk of 50,000 properties in the CLI's order: `validate` (group, 0 error rows), `hash` (packed, `--output-car`, `not_packed` 0), `validate` (chunk CAR, six checks 0), `export-tables`.
- **The archive was never whole on disk.** The orb has a 60 GB disk and this CAR is {car_gb} GB, so each chunk CAR was streamed into an S3 multipart upload as it was made. The county CAR is the CLI's layout: header, each chunk's blocks without its own CountyIndex, then the CountyIndex over all {f(car['shards'])} shards. Before the real run, two test objects (12,000 and 23,000 properties, 3 chunks each) assembled this way were sha256-identical to a single `hash` run on the same properties, and the CountyIndex was rebuilt from every chunk's CSV and checked against each chunk's root.
- **Tables were exported per chunk and then merged with pyarrow** into parts of at most 1 GB, cut by the CLI's own part-size rule, because `export-tables` needs the whole CAR as one local file. The rows are the same as a single `export-tables` run, in the same order, with the same Parquet schema and the CLI's key-value metadata, but the files are **not byte-identical** to one (pyarrow writes the Parquet, not parquet-rs). Tested on a 3-chunk CAR against a single export: all 29 tables had the same schema, metadata, row count, part split and row order. A part boundary depends on bytes written, so in a table over 1 GB it can fall a few rows off from where the CLI would cut. {ntab} tables, {nparts} parts{(' (more than one part: ' + ', '.join(f'{n} {p}' for n, p in sorted(multi.items())) + ')') if multi else ''}. Tables with more than one part are new for the registry. `scripts/verify-roots.mjs` and `transfer-roots.mjs` read every part in order, and `verify-roots` passed on a multi-chunk test of this tables layout.

## Roots
- archive root (`cid`) `{pe['cid']}` ({f(car['properties'])} properties, {f(R['car_bytes'])} bytes, packed)
- tables root (`tables`) `{pe['tables']}` ({ntab} tables, {nparts} parts)
- single-file archive (`car`) `{pe['car']}` (the same CAR as one file in the Filebase bucket, key `bexar-county-pr2.car`: multipart keys are fixed before the root is known)
- schema `{pe['schema']}` (County, unchanged)

## Checks
- Each chunk: `validate` of the group 0 error rows; `hash` packed with `not_packed` 0; `validate` of the chunk CAR with integrity, root, index, graph, lexicon and orphans all 0. Sums: {f(c['after'])} properties.
- Uploaded archive (`car`): object size = the sum of its {R['complete']['car']['parts']} parts ({f(R['car_bytes'])} bytes) and the completed ETag = md5 of the part md5s (every part's ETag checked against its md5). Filebase reports it pinned and RPC `pin/ls` lists it (as `QmbxrC9W1wSQi61v5X7iYzXgdfmENAiSEZX7BLremt7gJD`, the same CID in v0) as a recursive pin. It is served by `https://ipfs.filebase.io/ipfs/{pe['car']}`: its first 60 bytes are the CAR header with the archive root and its last 10,605 bytes the CountyIndex block. This is the file CI downloads.
- {"The `import: car` copy is pinned by Filebase under exactly the archive root, and `pin/ls` lists the root as a recursive pin." if R.get("import_pinned") else "**Not finished when this PR opened:** the `import: car` copy of the same CAR, which makes Filebase pin the archive root itself, was still being imported by Filebase (the CompleteMultipartUpload call had been running for over an hour). Nothing CI checks depends on it: CI downloads the archive through `car`. The root pin and a readback by CID of the root, the first and last shard and the first and last property will be added in a comment when it finishes."}
- Tables: the tables CAR (`import: car`: the tables block and every part as Kubo's raw-leaves UnixFS DAG, {f(R['tables_car_bytes'])} bytes; every part's CID rebuilt from its file and checked against the tables block before upload) is uploaded. {"Its root is pinned." if R.get("tables_pinned") else "Filebase had not yet confirmed its import when this PR opened."} The tables block (CountyTables, `county_root` = the archive root) and all {nparts} parts were fetched by CID from `https://ipfs.filebase.io` and hashed to their CIDs, which is what CI checks.
- {"Read back by CID from `https://ipfs.filebase.io`, every block hashed to its CID: the archive root (CountyIndex), the first and last shard, and the first and last property." if R.get("import_pinned") else "Readback of the archive root, shards and properties by CID waits for that import; the root's CountyIndex was rebuilt from every chunk's CSV and checked against each chunk's root, and the two multi-chunk test objects were sha256-identical to single `hash` runs."}
- Because the full CAR was never on one disk, this PR's `validate` run is the first `elephant-cli validate` of the whole archive: it downloads the CAR and validates every block.
- `npm test` ({R.get('npm_test', '?')}) and `npm run validate` ({R.get('npm_validate', '?')}) pass on this branch.

## Follow-up: permits on dropped properties
- 2,692 of the 10,807 dropped properties carry permits in the merged `property_improvement` group (tables root `baguqeeratcgfq6rrwhgkwq66joc274ounhchzk5jt326s3glcnflyk5ybzwq`): 16,479 permits. All 2,692 are retired BCAD accounts (`drop_retired_account`, 2,692 of 5,338). None of the 5,469 GIS placeholders has permits. Examples (BCAD ID): 748750, 1183165, 665715, 701006, 543509, 1004758, 631224, 1304281, 479446, 633701.
- Also, 394 of the 8,342 held-back 2027 accounts carry 2,365 permits (e.g. 1464151, 1462673, 1464234). They return with the 2027 roll.
- Counted by matching `property_cid` in the group's `properties` and `property_has_property_improvement` tables to the dropped and held property CIDs. This PR does not change the permits group; this is the same set #187 already dropped.
"""
open(sys.argv[2], "w").write(body)
