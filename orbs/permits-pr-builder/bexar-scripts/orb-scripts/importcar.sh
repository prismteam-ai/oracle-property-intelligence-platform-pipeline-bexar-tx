#!/bin/bash
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID=$FILEBASE_ACCESS_KEY AWS_SECRET_ACCESS_KEY=$FILEBASE_SECRET_KEY
O=~/bexar-data/converted/publish/property_improvement
R=$(jq -r .steps.hash.root $O/READY.json); T=$(jq -r .steps.export_tables.root $O/READY.json)
K=atlas/TX/bexar/property_improvement
A="aws --endpoint-url https://s3.filebase.com --region us-east-1"
if [ ! -f $O/importcar.done ]; then
  $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.import.car" --metadata import=car --only-show-errors > $O/importcar.log 2>&1; echo "archive import exit $?" >> $O/upload-status.txt
  $A s3 cp $O/tables/tables.car "s3://$FILEBASE_BUCKET/$K/$T.tables.import.car" --metadata import=car --only-show-errors >> $O/importcar.log 2>&1; echo "tables import exit $?" >> $O/upload-status.txt
  touch $O/importcar.done
fi
exec sleep infinity
