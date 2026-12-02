#!/usr/bin/env python3
"""Write pr3-body.md (County PR on publish/tx-bexar-county-3) from pr2b-final.json. usage: pr3_body.py <tests line>"""
import json, os, sys

H = os.path.expanduser("~")
OUT = f"{H}/bexar-data/converted/_work/publish/county/pr2b"
R = json.load(open(f"{OUT}/pr2b-final.json"))
c, mt, tc = R["counts"], R["tables"], R["tables_car"]
tests = sys.argv[1] if len(sys.argv) > 1 else "`npm test` and `npm run validate`: see below"
multi = ", ".join(f"{k} {len(v['parts']) if isinstance(v.get('parts'), list) else v.get('parts')}" for k, v in mt["tables"].items()
                  if (len(v["parts"]) if isinstance(v.get("parts"), list) else v.get("parts", 1)) > 1)
f = lambda n: f"{n:,}"
body = f"""**Supersedes #190's County group, which is now published** (#190 merged as 66990d8). This branch is on current `main` and has one commit, which changes only the `county` entry of `counties/TX/bexar.json` (`cid`, `tables`, `car`). #190's objects in Filebase, and their import, are unchanged.

## What changes against #190
#190's County group (748,618 properties: BCAD's record, BCAD tax 2021–2026 with the per-taxing-unit split, BCAD deeds, Tax Office 2003–2020) is kept as it is, with two additions:
- **Clerk deeds.** The Bexar County Clerk's recorded deeds are merged into the Sales data with the `bexar-sources.yaml` merge rule (`vendor/merge/merge_county.py`). A Clerk deed that matches a BCAD deed (instrument number with leading zeros ignored, else volume/book + page) replaces BCAD's deed and its sales history. Unmatched Clerk deeds are added and unmatched BCAD deeds stay. The Clerk records keep their own `source_http_request` (`clerk_` file prefix).
  - {f(c['clerk_properties'])} properties have Clerk output.
  - {f(c['clerk_deeds_replaced'])} Clerk deeds replaced the matching BCAD deeds, and {f(c['clerk_deeds_added_unmatched'])} were added unmatched. Those 7 are on 4 of the 17 properties that keep their published record, which carry no BCAD deeds.
  - These numbers equal an independent recount against #190's tables.
- **Added: found by BCAD ID probe (not in the account list).** These are {f(c['added_probe'])} BCAD accounts, each converted with the same runner and scripts as #190. None of them was in the group, the account list or `not-kept.json`.
  - **BCAD:** 2021–2025 exemption codes come from the Tax Office levy page, as in #190. 2,599 light-mode captures use it and 146 are full mode.
  - **Tax Office 2003–2020:** converted with `runner/convert.py` (track `tax-office`, `transforms/tax-office.scripts.zip`) and attached as #190 does. 2,057 accounts have 2003–2020 history (30,121 tax years).
    - 214 accounts share a CAN page with another probe account; the page on disk is the later fetch of the same URL, and is matched against that page's READY receipts.
    - 1455840 and 1455841 have no GeoId in BCAD, so they carry no Tax Office records.
  - **Not added (3):** 999281, 1000810 and 1460130. BCAD's record has no situs address, so its conversion is invalid.

## Counts
- before: 748,618 (#190's published group; #187's 729,119 − 10,807 dropped − 8,342 held + 38,648 added)
- added: {f(c['added_probe'])} probe-found BCAD accounts
- dropped / held: none beyond #190's (the same 10,807 dropped and 8,342 held 2027 accounts stay out)
- **after: {f(c['after'])}** = 748,618 + {f(c['added_probe'])}. That's about 99.88% of BCAD's 752,257 accounts.

## How it was built
- Nothing was reconverted for #190's properties. #190's County group was read back from its uploaded CAR (`car` above, ranged reads from `ipfs.filebase.io`). Each chunk was unpacked into property ZIPs and re-hashed. The proof was run before the build: #190's chunk 0 (50,000 properties) unpacked and re-hashed to #190's chunk-0 root, with the identical CSV.
- Then, per chunk of 50,000 properties in the CLI's order (16 chunks, the last 1,360):
  - Clerk merge; probe accounts inserted in sorted order.
  - `validate` (group, online, 0 error rows).
  - `hash` (packed, `--output-car`, `not_packed` 0).
  - `validate` (chunk CAR, six checks 0).
  - `export-tables`.
- The CAR was streamed into S3 multipart uploads and never held whole on disk, as for #190. The CountyIndex was rebuilt from every chunk's CSV and checked against each chunk's root. Per-chunk tables were merged with pyarrow as in #190: same rows, order, schema and metadata, but not byte-identical to a single CLI export.
- Elephant CLI 2 build `94db3af645d575a43462f3249978415585a271f0` (the build `validate.yml` pins).

## Roots
- archive root (`cid`) `{R['root']}` ({f(c['after'])} properties, {f(R['car_bytes'])} bytes, packed)
- tables root (`tables`) `{mt['root']}` ({len(mt['tables'])} tables, {mt['parts']} parts{'; more than one part: ' + multi if multi else ''})
- single-file archive (`car`) `{R['car_cid']}` (Filebase key `bexar-county-pr2b.car`)
- schema `bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq` (County, unchanged)

## Checks
- **Each chunk:** group `validate` had 0 error rows; `hash` packed with `not_packed` 0; chunk CAR `validate` had integrity, root, index, graph, lexicon and orphans all 0.
- **Counts gate:** 748,618 from #190 + {f(c['added_probe'])} probe = {f(c['after'])} = the CountyIndex. Clerk replaced + unmatched = all 1,648,706 Clerk deeds.
- **Archive file (`car`):**
  - Size = the sum of its {R['car_parts']} parts.
  - Completed ETag = md5 of the part md5s (`{R['car_etag']}`).
  - `pin/ls` lists it as recursive (`{R['car_cid_v0']}`).
  - Its header and CountyIndex, read back from `ipfs.filebase.io`, are byte-identical to the ones built.
- **Tables:**
  - Uploaded as `car-publication.md` documents (`elephant-cli upload <tables-dir> --api https://rpc.filebase.io`): every part added to the node with its CID equal to the index's, then the tiny `tables.car` imported and the tables root read back from the gateway. Tables root pinned: {R['tables_pinned']}.
  - The tables block (`county_root` = the archive root) and all {mt['parts']} parts were fetched by CID and hashed to their CIDs.
- **The `import: car` copy of the archive**, which pins the archive root itself, was still being completed by Filebase when this PR opened. Nothing CI checks depends on it.
- {tests}
"""
open(f"{OUT}/pr3-body.md", "w").write(body)
print(f"{OUT}/pr3-body.md")
