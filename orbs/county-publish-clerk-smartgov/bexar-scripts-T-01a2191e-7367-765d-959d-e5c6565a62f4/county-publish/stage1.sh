#!/bin/bash
# county-publish.md stage 1, as written, with the venv python (pyarrow). Stops on the first failure.
set -euo pipefail
PY="$HOME/bexar-data/venv/bin/python -I"
CLI=~/bexar-data/bin/elephant-cli
B=~/code/oracle-bexar-convert/bexar-convert
W=~/bexar-data/converted/_work
OUT=${OUT:-$W/publish/county/run2}
L=~/bexar-data/stage1.log
st() { echo "$(date -u +%FT%TZ) $*" | tee -a $L; }
[ -f ~/bexar-data/stage1.done ] && exec sleep infinity
st "build"; $PY $B/publish/rebuild_published_county.py build $W/publish/published-county $W/lexicon $W/publish/county/keep.json $W/publish/published-county/rebuilt >>$L 2>&1
st "verify"; $PY $B/publish/rebuild_published_county.py verify $W/publish/published-county $W/publish/published-county/rebuilt $CLI --sample 500 >>$L 2>&1
st "finalize -> $OUT"; $PY $B/publish/finalize_county.py --out $OUT --published $W/publish/published-county/rebuilt \
  --keep $W/publish/county/keep.json --gap ~/bexar-data/bcad/account-list/in-list-not-published.txt >>$L 2>&1
st "stage1 done"; touch ~/bexar-data/stage1.done; exec sleep infinity
