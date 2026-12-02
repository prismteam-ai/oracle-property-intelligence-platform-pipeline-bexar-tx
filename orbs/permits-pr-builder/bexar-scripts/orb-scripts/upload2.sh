#!/bin/bash
# v2 uploads: CAR object (Atlas `car`), import=car for archive + tables, RPC upload of the archive and tables.
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID=$FILEBASE_ACCESS_KEY AWS_SECRET_ACCESS_KEY=$FILEBASE_SECRET_KEY
O=~/bexar-data/converted2/publish/property_improvement
CLI=~/bexar-data/bin/elephant-cli
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 --cli-read-timeout 600"
R=$(jq -r .steps.hash.root $O/READY.json); T=$(jq -r .steps.export_tables.root $O/READY.json)
K=atlas/TX/bexar/property_improvement
S=$O/upload-status.txt
if [ ! -f $O/upload.started ]; then
  touch $O/upload.started
  ( $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.car" --only-show-errors > $O/carobj.log 2>&1; echo "carobj exit $?" >> $S ) &
  ( $A s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K/$R.import.car" --metadata import=car --only-show-errors > $O/importcar.log 2>&1; echo "archive import exit $?" >> $S ) &
  ( $A s3 cp $O/tables/tables.car "s3://$FILEBASE_BUCKET/$K/$T.tables.import.car" --metadata import=car --only-show-errors > $O/importtables.log 2>&1; echo "tables import exit $?" >> $S ) &
  ( $CLI upload $O/bexar-property_improvement.car --api https://rpc.filebase.io --timeout 1800 --output-json $O/archive-upload.json > $O/archive-upload.log 2>&1; echo "archive rpc exit $?" >> $S ) &
  ( $CLI upload $O/tables --api https://rpc.filebase.io --timeout 1800 --output-json $O/tables-upload.json > $O/tables-upload.log 2>&1; echo "tables rpc exit $?" >> $S ) &
  wait
fi
exec sleep infinity
