#!/bin/bash
# Part 6: the complete tables CAR (tables block + 7 part DAGs + every archive block) as an import=car object.
set -u
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY"
O=~/bexar-data/converted9/publish/pi-pr6; F=~/bexar-data/converted9/publish/tables-full.import.car
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 --cli-read-timeout 3600"
T=$(jq -r .steps.export_tables.root $O/READY.json); K=atlas/TX/bexar/property_improvement; S=$O/upload-status.txt
if [ ! -f $O/tablesfull.started ]; then
  touch $O/tablesfull.started
  $A s3 cp $F "s3://$FILEBASE_BUCKET/$K/$T.tables-full.import.car" --metadata import=car --only-show-errors > $O/importtablesfull.log 2>&1; echo "tables full import exit $?" >> $S
fi
exec sleep infinity
