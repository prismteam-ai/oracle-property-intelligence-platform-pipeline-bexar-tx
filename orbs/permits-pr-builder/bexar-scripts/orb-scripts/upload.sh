#!/bin/bash
# Upload archive CAR + tables via the Filebase Kubo RPC (elephant-cli upload), and the CAR as a single
# file object in the bucket (Atlas `car` field). Writes *.json / *.log next to the CAR, then idles.
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
O=~/bexar-data/converted/publish/property_improvement
CLI=~/bexar-data/bin/elephant-cli
ROOT=$(jq -r .steps.hash.root $O/READY.json)
K="atlas/TX/bexar/property_improvement/$ROOT.car"
cd $O
if [ ! -f upload.done ]; then
  ( $CLI upload $O/bexar-property_improvement.car --api https://rpc.filebase.io --timeout 1800 --output-json $O/archive-upload.json > $O/archive-upload.log 2>&1; echo "archive exit $?" >> $O/upload-status.txt ) &
  ( $CLI upload $O/tables --api https://rpc.filebase.io --timeout 1800 --output-json $O/tables-upload.json > $O/tables-upload.log 2>&1; echo "tables exit $?" >> $O/upload-status.txt ) &
  ( AWS_ACCESS_KEY_ID=$FILEBASE_ACCESS_KEY AWS_SECRET_ACCESS_KEY=$FILEBASE_SECRET_KEY ~/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 \
      s3 cp $O/bexar-property_improvement.car "s3://$FILEBASE_BUCKET/$K" --only-show-errors > $O/carobj-upload.log 2>&1; echo "carobj exit $?" >> $O/upload-status.txt ) &
  wait
  touch upload.done
fi
exec sleep infinity
