#!/bin/bash
# Sync the county-build parts from Filebase until MANIFEST.txt is there, then once more, then idle.
D=/home/user/bexar-data/incoming; L=/home/user/bexar-data/incoming.log
while true; do
  /home/user/.local/bin/fb s3 sync 's3://$BUCKET/transfer/county-build/' "$D" --only-show-errors >>"$L" 2>&1
  if [ -f "$D/MANIFEST.txt" ]; then
    /home/user/.local/bin/fb s3 sync 's3://$BUCKET/transfer/county-build/' "$D" --only-show-errors >>"$L" 2>&1
    echo "$(date -u +%FT%TZ) done" >>"$L"; touch "$D/.synced"; exec sleep infinity
  fi
  echo "$(date -u +%FT%TZ) $(ls "$D" | wc -l) files" >>"$L"; sleep 60
done
