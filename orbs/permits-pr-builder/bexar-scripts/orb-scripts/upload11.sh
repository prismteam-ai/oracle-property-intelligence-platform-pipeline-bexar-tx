#!/bin/bash
# Part 7: archive as import=car, CAR as a file object, tables as import=car (tables-full fallback built separately if refused).
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID=$FILEBASE_ACCESS_KEY AWS_SECRET_ACCESS_KEY=$FILEBASE_SECRET_KEY
O=~/bexar-data/converted11/publish/pi-pr7
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 --cli-read-timeout 600"
R=$(jq -r .steps.hash.root $O/READY.json); T=$(jq -r .steps.export_tables.root $O/READY.json)
K=atlas/TX/bexar/property_improvement; S=$O/upload-status.txt
if [ ! -f $O/upload.started ]; then
  touch $O/upload.started
  ( $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.car" --only-show-errors > $O/carobj.log 2>&1; echo "carobj exit $?" >> $S ) &
  ( $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.import.car" --metadata import=car --only-show-errors > $O/importcar.log 2>&1; echo "archive import exit $?" >> $S ) &
  ( $A s3 cp $O/tables/tables.car "s3://$FILEBASE_BUCKET/$K/$T.tables.import.car" --metadata import=car --only-show-errors > $O/importtables.log 2>&1; echo "tables import exit $?" >> $S ) &
  wait; echo "done $(date -u +%T)" >> $S
fi
