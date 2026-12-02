#!/bin/bash
# Part 4 tables parts: each part as its own object, plus elephant-cli upload over the Kubo RPC.
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY"
O=~/bexar-data/converted5/publish/pi-pr4
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 --cli-read-timeout 600"
T=$(jq -r .steps.export_tables.root $O/READY.json); K=atlas/TX/bexar/property_improvement; S=$O/upload-status.txt
if [ ! -f $O/parts.started ]; then
  touch $O/parts.started
  for p in $O/tables/*/part-*.parquet; do
    t=$(basename $(dirname $p))
    ( $A s3 cp $p "s3://$FILEBASE_BUCKET/$K/tables/$T/$t/$(basename $p)" --only-show-errors > $O/part-$t.log 2>&1; echo "part $t exit $?" >> $S ) &
  done
  ( timeout 2400 ~/bexar-data/bin/elephant-cli upload $O/tables --api https://rpc.filebase.io --timeout 1800 --output-json $O/tables-upload.json > $O/tables-upload.log 2>&1; echo "tables rpc exit $?" >> $S ) &
  wait; echo "parts done $(date -u +%T)" >> $S
fi
exec sleep infinity
