#!/usr/bin/env bash
# Stage 3 for TX/bexar County: after stage 2 read both roots back, open the Atlas PR from the fork. Never merges.
set -uo pipefail
OUT=${1:?run dir}; UPLOG=${2:?upload log}; CLI=$HOME/bexar-data/bin/elephant-cli
REPO=elephant-xyz/atlas; FORK=utkuozdil-elephant/atlas; BR=publish/tx-bexar-county; CLONE=$HOME/bexar-data/atlas-pr-county
ts() { date -u +%FT%TZ; }
retry() { local i; for i in 1 2 3 4 5; do "$@" && return 0; echo "$(ts) retry $i: $*" | cut -c1-200; sleep 30; done; return 1; }
G() { git -c credential.helper= -c "credential.helper=!$(command -v gh) auth git-credential" "$@"; }
echo "$(ts) waiting for stage 2"
until grep -qE 'DONE both roots read back|STOPPED' "$UPLOG"; do sleep 60; done
grep -q 'DONE both roots read back' "$UPLOG" || { echo "$(ts) STOPPED: stage 2 did not finish; no PR"; exit 1; }
ROOT=$(python3 -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['hash']['root'])")
TROOT=$(python3 -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['export_tables']['root'])")
echo "$(ts) sync fork"
retry gh repo sync "$FORK" --source "$REPO" --branch main || { echo "$(ts) STOPPED: fork sync failed"; exit 1; }
rm -rf "$CLONE"; retry G clone -q "https://github.com/$FORK.git" "$CLONE" || { echo "$(ts) STOPPED: clone failed"; exit 1; }
cd "$CLONE" && git checkout -q -b "$BR"
LIVE=$(python3 -c "import json;print(json.load(open('counties/TX/bexar.json'))['groups']['county']['cid'])")
[ "$LIVE" = baguqeerapnsnr5xcjlhcjrwe7bqrt43fjav46ctium4edxn3f3leemcttc6q ] || { echo "$(ts) STOPPED: live County entry is $LIVE, not the one rebuilt from"; exit 1; }
echo "$(ts) export-tables against the synced page"
T=$(mktemp -d "$HOME/bexar-data/converted/_work/publish/county/pr-tables.XXXX")
ELEPHANT_SCHEMA_CACHE_DIR=$HOME/bexar-data/converted/_work/schema-cache-live/finalize-county TOKIO_WORKER_THREADS=4 nice -n 10 \
  "$CLI" --json export-tables "$OUT/bexar-county.car" --output "$T/tables" --output-json "$T/export.json" \
  --atlas-page counties/TX/bexar.json --county bexar --state TX --fips 48029 > "$T/export.log" 2>&1 || { echo "$(ts) STOPPED: export-tables failed"; exit 1; }
GOT=$(python3 -c "import json;print(json.load(open('$T/export.json'))['root'])"); rm -rf "$T"
[ "$GOT" = "$TROOT" ] || { echo "$(ts) STOPPED: tables root $GOT differs from the uploaded $TROOT"; exit 1; }
FILES=$(git status --porcelain | awk '{print $2}'); [ "$FILES" = counties/TX/bexar.json ] || { echo "$(ts) STOPPED: unexpected changes: $FILES"; exit 1; }
python3 -I - "$ROOT" "$TROOT" <<'PY' || { echo "$(ts) STOPPED: page diff is not only groups.county"; exit 1; }
import json, subprocess, sys
old = json.loads(subprocess.run(["git", "show", "HEAD:counties/TX/bexar.json"], capture_output=True, text=True).stdout)
new = json.load(open("counties/TX/bexar.json"))
assert {k: v for k, v in old.items() if k != "groups"} == {k: v for k, v in new.items() if k != "groups"}
assert {k: v for k, v in old["groups"].items() if k != "county"} == {k: v for k, v in new["groups"].items() if k != "county"}
assert new["groups"]["county"]["cid"] == sys.argv[1] and new["groups"]["county"]["tables"] == sys.argv[2]
PY
git -c user.name="$(git config --global user.name)" -c user.email="$(git config --global user.email)" \
  commit -q -am "Publish TX bexar county" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
retry G push -q -u origin "$BR" || { echo "$(ts) STOPPED: push failed"; exit 1; }
URL=""
for i in 1 2 3 4 5; do
  URL=$(gh pr create --repo "$REPO" --base main --head "utkuozdil-elephant:$BR" --title "Publish TX bexar county" \
        --body-file "$OUT/pr-body.md" --reviewer movsiienko --reviewer samandun --reviewer mrndacreative 2>&1 | grep -o 'https://github.com/[^ ]*/pull/[0-9]*') && break
  sleep 30
done
[ -n "$URL" ] || { echo "$(ts) STOPPED: PR not created"; exit 1; }
echo "$URL" > "$OUT/atlas-pr-url.txt"; echo "$(ts) PR $URL"
for i in $(seq 1 120); do
  s=$(gh pr checks "$URL" 2>/dev/null | awk -F'\t' '$1=="validate"{print $2}')
  echo "$(ts) validate: ${s:-not started (a maintainer may need to approve the fork run)}"
  case "$s" in pass|fail) break ;; esac
  sleep 300
done
echo "$(ts) STAGE3 END"
