# Bexar permits: publish checklist (TX/bexar/property_improvement)

Utku's decision (2026-11-26): publish the Bexar permits early as their own data group, without
waiting for BCAD's County group. The new archive **supersedes** the published permits group: it
carries all 451,849 published San Antonio permits (190,796 properties) unchanged, plus the San
Antonio legacy permits (1998-01-01..2020-11-29) and the suburban city permits.

CLI: Elephant CLI 2 `2.0.0-alpha.0`, build `94db3af645d575a43462f3249978415585a271f0`
(`~/bexar-data/bin/elephant-cli`, sha256 `b02756b6…`), packed layout. Hash, validate, export
and upload with this one binary. Atlas `validate.yml` pins the same build.

```bash
CLI=~/bexar-data/bin/elephant-cli
OUT=~/bexar-data/converted/publish/property_improvement   # written by the runner (stage 1)
CAR=$OUT/bexar-property_improvement.car
```

## Stage 1: Local (automatic, no approval)

The conversion runner (`bexar-convert/runner/convert.py`, PID in `~/bexar-data/converted/runner.lock`)
starts `bexar-convert/publish/finalize_pi.py` once, when `sa-permits` and `city-permits` are both
`done` in `~/bexar-data/converted/progress.json`. That means captures complete, every prepared
property converted, and no track halted. It stops after export:

1. Check that the live Atlas `property_improvement` entry is still the published set that was rebuilt
   (`baguqeerasrzynv4…`). If it changed, it stops (FAILED.json).
2. Merge (`merge_pi.py`): published permits unchanged and first, new permits appended; a new permit
   whose number is already on the property is dropped. San Antonio rows whose A/P # is published are
   already dropped by the build; request_identifier = permit number is checked.
3. `validate` the group (live lexicon), `hash` (packed) → CAR, `validate` the CAR (six checks),
   `export-tables` writing the entry into a **local copy** of `counties/TX/bexar.json`.
4. `READY.json` (all CIDs, counts, check results) or `FAILED.json`.

**Appending to a merged group (pending build, e.g. BuildSA parts):** the published base is the merged
group's own directory, not a table rebuild (`rebuild_published_pi.py` cannot reproduce the #188 legacy
records' null keys). `publish/published_from_group.py <group-dir> <base-dir>` re-hashes the group, and
`SOURCE.json` records that root, which step 1 then checks against the live entry. Then run
`finalize_pi.py --published <base-dir> --atlas-page-from <file> <track>=<props> ...` with every pending
part's props. Each new BuildSA part is built with `BEXAR_PUBLISHED_PI_DIR` set to the pending build's
`tables/`, so earlier parts are not added twice (`tracks/buildsa-permits/README.md`).

Check before stage 2: `progress.json` → `permits_publish.state == "ready"`, then read `$OUT/READY.json`:
group errors 0, CAR errors 0, `atlas_page.other_groups_unchanged == true`. Note `stale_car_field`
(see stage 3).

## Stage 2: IPFS upload, Filebase (Utku approves; needs credentials)

**Missing today:** `FILEBASE_ACCESS_KEY`, `FILEBASE_SECRET_KEY`, `FILEBASE_BUCKET` are not in the
environment, the shell profiles or the macOS Keychain. Utku provides them, in a mode-0600 env file
outside Git or exported in the shell that runs the upload. Never print them.

```bash
set -a; . ~/.config/bexar/filebase.env; set +a          # mode 0600, outside Git (Utku creates it)
$CLI upload $CAR            --api https://rpc.filebase.io --output-json $OUT/archive-upload.json
$CLI upload $OUT/tables     --api https://rpc.filebase.io --output-json $OUT/tables-upload.json
# readback from a public gateway (upload already checks the provider's gateway)
ROOT=$(jq -r .steps.hash.root $OUT/READY.json); TROOT=$(jq -r .steps.export_tables.root $OUT/READY.json)
curl -fsS -o /dev/null -w '%{http_code}\n' "https://ipfs.io/ipfs/$ROOT?format=raw"
curl -fsS -o /dev/null -w '%{http_code}\n' "https://ipfs.io/ipfs/$TROOT?format=raw"
```

Approve: the two uploads (they publish the data to IPFS), and the bucket they go to.

## Stage 3: Atlas PR (Utku approves opening it; a code owner merges)

- Account `utkuozdil-elephant` has **pull only** on `elephant-xyz/atlas`, so the PR goes from the fork
  `utkuozdil-elephant/atlas`. The fork was last pushed 2026-09-24; sync it first (a write to the fork).
- `car` field: the live `property_improvement` entry carries `car` (the old archive as one CAR file).
  `export-tables` drops it when it writes the new entry (dry run: `stale_car_field: false`), so the
  PR diff is `cid` and `tables` changed and `car` removed. Adding a `car` for the new archive is optional
  (an 850 MB CAR uploaded as a file to the Filebase bucket; its object CID) and only speeds up Atlas's
  download. `county` (with its own `car`) is untouched.

```bash
gh repo sync utkuozdil-elephant/atlas --source elephant-xyz/atlas --branch main
git clone https://github.com/utkuozdil-elephant/atlas ~/bexar-data/atlas-pr && cd ~/bexar-data/atlas-pr
git checkout -b publish/tx-bexar-property_improvement
cp $OUT/atlas/counties/TX/bexar.json counties/TX/bexar.json
git diff --stat                         # exactly one file: counties/TX/bexar.json, only property_improvement
git add counties/TX/bexar.json && git commit -m "Publish TX bexar property_improvement"
git push -u origin publish/tx-bexar-property_improvement
gh pr create --repo elephant-xyz/atlas --base main \
  --head utkuozdil-elephant:publish/tx-bexar-property_improvement \
  --title "Publish TX bexar property_improvement" \
  --body-file $OUT/pr-body.md            # archive root, tables root, schema CID, counts, gateway
gh pr checks --repo elephant-xyz/atlas <pr> --watch
```

- A PR from a fork gets no repository secrets; `validate` uses the public gateways only (the roots
  must be served there), and a maintainer may have to approve the workflow run.
- Merge: a code owner (`movsiienko`, `sean-cedar`, `samandun`, `mrndacreative`). Never self-merge.
- An automatic revert after merge = failed publication: re-upload, confirm readback, open a new PR.

Approve: opening the PR (fork sync + push + PR). Ask a code owner to merge.

## Stage 4: IPNS (automatic on merge; verify only)

No IPNS key is needed on our side: the Atlas `publish` workflow repoints `elephant-atlas`
(`k51qzi5uqu5dhzmj1jtn06idud425ozwdjjjn4eu7q01g2t814h7rw4du0nd04`) with the org's secrets.
Before the merge it resolves to index `bafkreifh2ckorhhnx6775bzmvztu4ojh2mipniku2347gts4odav6nzdeq`.

```bash
ipfs name resolve k51qzi5uqu5dhzmj1jtn06idud425ozwdjjjn4eu7q01g2t814h7rw4du0nd04   # local kubo is running
gh api 'repos/elephant-xyz/atlas/commits?per_page=1&path=index.json' --jq '.[0].commit.message'
# fetch the index by that CID, check its CID, and confirm TX/bexar property_improvement.cid == $ROOT
npx -y @elephant-xyz/mcp@2 sync
# then MCP: listAtlasCounties; getAtlasDatasetInfo {state: "TX", county: "bexar", dataGroup: "property_improvement"}
```

Not published until the global IPNS and the synchronized MCP snapshot show the new root.

## Stage 5: Persist load (automatic if the copy step runs; verify, Utku approves any AWS change)

Persist loads Atlas as the registered IPFS index `elephant_atlas` (format `atlas-index-v1`); it is
active today at index `bafkreifh2…` with `TX/bexar/property_improvement` = 451,849 permits on
190,796 properties. After the Atlas publish, the Atlas `index-s3` job copies the new `index.json`
to the install's index bucket, and the 15-minute sync copies the new Parquet parts.

```text
MCP persist: list_indexes                → elephant_atlas.active.index_cid == new IPNS index CID
MCP persist: describe_index elephant_atlas scope=TX/bexar/property_improvement
                                          → property_improvement rows == READY.json permits
```

If `active.index_cid` stays old for over an hour: check the Atlas `index-s3` job of the publish run.
If it did not run, someone with AWS access to the install uploads `index.json` by hand
(`skills/configure-persist-product/reference/registered-ipfs-indexes.md` §1). Approve: any AWS write.
This step needs no Persist write from us.

## Stage 6: Metrics (to be defined)

The repository docs do not define a Bexar "Metrics" stage. Candidates: Persist metrics catalog
backfill/activation (`configure-persist-product`, Uxie), or the elephant.xyz hero facts (Watchog).
Utku to name the metric(s) and target before this stage.

## Dry run (2026-11-26, partial captures)

Published 190,796 properties / 451,849 permits rebuilt from the published tables, every record
CID-identical, 500/500 sampled properties hash (`--linked`) to their published roots. Plus a sample
of the new permits: 4,073 San Antonio legacy properties (every 25th of 101,828 built so far) and all
1,877 city-permit properties. Result: 195,160 properties, 478,748 permits (published 451,849 kept;
1,583 published properties extended; 4,364 new properties); group validate 0 errors; hash packed
195,160, not_packed 0, 975,841 blocks, 850 MB CAR; CAR checks integrity/root/index/graph/lexicon/
orphans all 0; 7 tables, 7 parts; page diff only `property_improvement`. A rerun gave the same root
and a byte-identical CAR. Merge 2-3 min, validate 15-20 s, hash ~1 min, export ~20 s.

## Evidence to keep

`READY.json`, `merge-report.json`, `group-errors.csv`, `hash.csv`, `car-validate.json`,
`car-errors.csv`, `tables-export.json`, both upload summaries, PR URL and check state, merge commit,
resolved IPNS index CID, MCP sync output, Persist `active.index_cid`.
