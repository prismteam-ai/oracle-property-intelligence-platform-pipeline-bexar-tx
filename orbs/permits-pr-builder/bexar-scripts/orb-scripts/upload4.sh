#!/bin/bash
# PR uploads: CAR file object (Atlas `car`), archive import=car, each tables part as its own object, tables.car import=car.
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID=$FILEBASE_ACCESS_KEY AWS_SECRET_ACCESS_KEY=$FILEBASE_SECRET_KEY
O=~/bexar-data/converted3/publish/pi-pr
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 --cli-read-timeout 600"
R=$(jq -r .steps.hash.root $O/READY.json); T=$(jq -r .steps.export_tables.root $O/READY.json)
K=atlas/TX/bexar/property_improvement
S=$O/upload-status.txt
if [ ! -f $O/upload.started ]; then
  touch $O/upload.started
  ( $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.car" --only-show-errors > $O/carobj.log 2>&1; echo "carobj exit $?" >> $S ) &
  ( $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.import.car" --metadata import=car --only-show-errors > $O/importcar.log 2>&1; echo "archive import exit $?" >> $S ) &
  for p in $O/tables/*/part-*.parquet; do
    t=$(basename $(dirname $p))
    ( $A s3 cp $p "s3://$FILEBASE_BUCKET/$K/tables/$T/$t/$(basename $p)" --only-show-errors > $O/part-$t.log 2>&1; echo "part $t exit $?" >> $S ) &
  done
  wait
  $A s3 cp $O/tables/tables.car "s3://$FILEBASE_BUCKET/$K/$T.tables.import.car" --metadata import=car --only-show-errors > $O/importtables.log 2>&1; echo "tables import exit $?" >> $S
  echo "done $(date -u +%T)" >> $S
fi
exec sleep infinity
