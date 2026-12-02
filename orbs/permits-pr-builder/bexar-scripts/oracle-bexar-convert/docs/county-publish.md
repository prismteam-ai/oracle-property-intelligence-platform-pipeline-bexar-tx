# Bexar County group: early publish checklist (TX/bexar/county)

Utku's decision (2026-11-26): publish the County group early, as its own Atlas PR, before BCAD's full run
finishes. Team guide: `skills/use-oracle/reference/pipeline-reporting.md` (team kit 0.202.0). Stage 1 is a local
dry run; stages 2–6 need the approvals listed.

CLI: Elephant CLI 2 `2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`
(`~/bexar-data/bin/elephant-cli`), packed layout. Atlas `validate.yml` pins the same build.

```bash
CLI=~/bexar-data/bin/elephant-cli
OUT=~/bexar-data/converted/_work/publish/county/run1      # dry-run output (READY.json, CAR, tables, page)
CAR=$OUT/bexar-county.car
```

## What the group holds

| Set | Properties | Source |
|---|---|---|
| Published, on BCAD's 2026 roll (in BCAD's account list) | 709,970 | Atlas tables, rebuilt unchanged, every record CID-checked |
| Gap: on BCAD's list, not published | 38,648 | BCAD conversion (BCAD's property record), plus Tax Office 2003–2020 where converted |
| **Total** | **748,618** | 99.52% of 752,257 (BCAD 2026 certified Real + Mobile Home accounts) |

Not in the group (they would leave Atlas when this group supersedes the published one; needs Utku's yes):

| Published set | Properties | Finding (BCAD samples) | Proposal |
|---|---|---|---|
| GIS placeholder IDs ≤ 0 (15 IDs: -1, -1010 … -1999) | 5,466 | GIS polygons with no BCAD account; empty property record (LandParcel, no address) | drop |
| GIS placeholder ID 9999 | 3 | same | drop |
| Retired BCAD accounts (published, not on the list, ID < 1,457,752) | 5,338 | HTTP 204 on 2026 and 2027 (23/23 sampled): deleted or merged, on no roll | drop |
| New 2027 accounts (published, not on the list, ID ≥ 1,457,752) | 8,342 | HTTP 500 on 2026, 200 Real on 2027 (17/17 sampled): created May–Aug 2026 by splits and plats | hold until the 2027 roll is certified; keeping them puts County at 100.63% |

Kept published properties keep their published records until BCAD's full run finishes; the final merge then uses
BCAD's property record for them too (`decisions.md`), with the Tax Office 2003–2020 records.

## Dry run result (2026-11-26, `~/bexar-data/converted/_work/publish/county/run1/READY.json`)

- Published properties kept: 709,970. Rebuilt from the 21 published County tables; every record reproduces its
  published CID (1,415,311 addresses, 708,281 tax, 705,433 sales, 572,699 persons, 132,734 companies, 710,319 shapes).
  500/500 sampled properties hash (packed, the published layout) to their published County and Seed roots.
- Gap added: 38,648 (BCAD record). 28,045 carry Tax Office 2003–2020 (389,434 tax years). The other 10,603 have none
  yet: about 7,500 have no 2003–2020 history, and about 3,000 wait for the Tax Office capture.
- Not added from the gap: 633905 (BCAD has no situs; its account-list seed address has no fields, so it fails
  the live lexicon) and 1237742 (never captured: BCAD answers HTTP 204, retired).
- Group validate: 748,618 properties, 1,497,236 data groups, 0 errors. Hash: packed 748,618, not_packed 0,
  3,743,241 blocks, 7.4 GB CAR. CAR checks integrity/root/index/graph/lexicon/orphans all 0.
- Archive root `baguqeeravv5tmptui4oyy4d7wfm23tgntpprsaeaiyhkv3x775hzu2k7tuya`; tables root
  `baguqeeraoaqv5t7louhpcaq4a2wxxctaglffhp6yxkwths75cg3nqtsodo7a` (32 tables, 32 parts). Hash and export run again
  on the same group: same roots, byte-identical CAR.
- Atlas page diff: only `groups.county` (`cid`, `tables`; the old `car` key is dropped). `property_improvement` unchanged.
- Not in this publish, for kept published properties: BCAD's 2021–2026 tax, exemptions, structures and deeds, and
  the Tax Office 2003–2020 records. They keep the published record until BCAD's full run and the final merge.

## Stage 1: Local (dry run, no approval)

```bash
B=~/code/oracle-bexar-convert/bexar-convert
W=~/bexar-data/converted/_work
python3 -I $B/publish/rebuild_published_county.py build  $W/publish/published-county $W/lexicon $W/publish/county/keep.json $W/publish/published-county/rebuilt
python3 -I $B/publish/rebuild_published_county.py verify $W/publish/published-county $W/publish/published-county/rebuilt $CLI --sample 500
python3 -I $B/publish/finalize_county.py --out $OUT --published $W/publish/published-county/rebuilt \
  --keep $W/publish/county/keep.json --gap ~/bexar-data/bcad/account-list/in-list-not-published.txt
```

Check `READY.json`: group errors 0, CAR checks all 0, `atlas_page.other_groups_unchanged`, and
`steps.merge.output_properties` ≤ the official count. Run it twice: the root must be identical.

## Stage 2: IPFS upload, Filebase (automatic once the CAR and tables validate; needs the keys)

Utku approved automatic uploads (2026-11-26 17:08 UTC). **Missing:** `FILEBASE_ACCESS_KEY`, `FILEBASE_SECRET_KEY`,
`FILEBASE_BUCKET` (`elephant-oracle-county-repair`) are not on this laptop. One large upload at a time; on a
failure retry at 15, 30 and 60 minutes, then stop and report.

```bash
set -a; . ~/.config/bexar/filebase.env; set +a          # mode 0600, outside Git; never printed
$CLI upload $CAR        --api https://rpc.filebase.io --output-json $OUT/archive-upload.json
$CLI upload $OUT/tables --api https://rpc.filebase.io --output-json $OUT/tables-upload.json
ROOT=$(jq -r .steps.hash.root $OUT/READY.json); TROOT=$(jq -r .steps.export_tables.root $OUT/READY.json)
curl -fsS -o /dev/null -w '%{http_code}\n' "https://ipfs.io/ipfs/$ROOT?format=raw"
curl -fsS -o /dev/null -w '%{http_code}\n' "https://ipfs.io/ipfs/$TROOT?format=raw"
```

## Stage 3: Atlas PR (Oracle opens; a code owner approves; Utku merges)

`utkuozdil-elephant` has pull only on `elephant-xyz/atlas`, so the PR goes from the fork, which must be synced first.
One county per PR; the page diff is only the `county` group (`cid`, `tables`; the old `car` key is dropped by
`export-tables`). If the permits PR is open at the same time, publish them one after the other (one PR per county).

```bash
gh repo sync utkuozdil-elephant/atlas --source elephant-xyz/atlas --branch main
git clone https://github.com/utkuozdil-elephant/atlas ~/bexar-data/atlas-pr-county && cd ~/bexar-data/atlas-pr-county
git checkout -b publish/tx-bexar-county
cp $OUT/atlas/counties/TX/bexar.json counties/TX/bexar.json && git diff --stat   # one file
git commit -am "Publish TX bexar county" && git push -u origin publish/tx-bexar-county
gh pr create --repo elephant-xyz/atlas --base main --head utkuozdil-elephant:publish/tx-bexar-county \
  --title "Publish TX bexar county" --body-file $OUT/pr-body.md \
  --reviewer movsiienko --reviewer samandun --reviewer mrndacreative
gh pr checks --repo elephant-xyz/atlas <pr> --watch
```

Link the PR in the county's Asana story. Never merge it ourselves; an automatic revert is a failed publication.

## Stage 4: IPNS (Atlas publish job; verify only)

The publish job copies both roots to `elephant-atlas`, rewrites `index.json` and repoints
`k51qzi5uqu5dhzmj1jtn06idud425ozwdjjjn4eu7q01g2t814h7rw4du0nd04` (50–100 minutes for a large county).

```bash
ipfs name resolve k51qzi5uqu5dhzmj1jtn06idud425ozwdjjjn4eu7q01g2t814h7rw4du0nd04
gh api 'repos/elephant-xyz/atlas/commits?per_page=1&path=index.json' --jq '.[0].commit.message'
npx -y @elephant-xyz/mcp@2 sync    # then listAtlasCounties; getAtlasDatasetInfo {state:"TX", county:"bexar", dataGroup:"county"}
```

## Stage 5: Persist · MCP (a Prism Team Member)

A Prism Team Member releases the load into System flow `atlas-county-persist-load` (at most four at once). Oracle
does not start loads. Persist's registered IPFS index `elephant_atlas` picks up the new `index.json` within about
15 minutes of the Atlas copy job; check `list_indexes` (active `index_cid`) and `describe_index`
`TX/bexar/county` (properties = 748,618).

## Stage 6: Persist · Metrics (a Prism Team Member)

County metrics are computed from the load by a Prism Team Member; nothing for Oracle to run.

## Board (pipeline-reporting.md)

Local = mined ÷ official. With the parcel-counts PR (TX,bexar 739,972 → 752,257) merged and this group
published: 748,618 ÷ 752,257 = **99.52%**. Without the PR it would read 101.17% (above 100%: stop and alert).
