#!/bin/bash
# Upload run2/tables to Filebase (Kubo RPC) now, same command and env as upload_county.sh; does not wait for the archive.
OUT=$HOME/bexar-data/converted/_work/publish/county/run2; L=$HOME/bexar-data/tables-up.log
[ -f ~/bexar-data/tables-up.done ] && exec sleep infinity
export ELEPHANT_SCHEMA_CACHE_DIR=$HOME/bexar-data/converted/_work/schema-cache-live/finalize-county TOKIO_WORKER_THREADS=4
set -a; . "$HOME/.config/bexar/filebase.env"; set +a
for w in 0 900 1800 3600; do
  [ $w -gt 0 ] && { echo "$(date -u +%FT%TZ) retry in $w s" >>$L; sleep $w; }
  echo "$(date -u +%FT%TZ) upload tables" >>$L
  if nice -n 10 $HOME/bexar-data/bin/elephant-cli upload $OUT/tables --api https://rpc.filebase.io --timeout 1800 --output-json $OUT/tables-upload.early.json >>$L 2>&1; then
    echo "$(date -u +%FT%TZ) tables ok" >>$L; touch ~/bexar-data/tables-up.done; exec sleep infinity
  fi
done
echo "$(date -u +%FT%TZ) tables FAILED" >>$L; exec sleep infinity
