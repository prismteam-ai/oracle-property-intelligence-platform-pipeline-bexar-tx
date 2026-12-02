#!/bin/bash
set -a; . ~/.config/bexar/filebase.env; set +a
O=~/bexar-data/converted3/publish/pi-pr; S=$O/upload-status.txt
if [ ! -f $O/tables-rpc.started ]; then
  touch $O/tables-rpc.started
  ~/bexar-data/bin/elephant-cli upload $O/tables --api https://rpc.filebase.io --timeout 1800 --output-json $O/tables-upload.json > $O/tables-upload.log 2>&1; echo "tables rpc exit $?" >> $S
fi
exec sleep infinity
