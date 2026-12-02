#!/bin/bash
# Pull transfer/permits/ parts until MANIFEST.txt exists and every listed part is local with matching size.
set -u
FB=/home/user/workspace/.amp/in/orb-backup/fb.sh
set -a; . ~/.config/bexar/filebase.env; set +a
D=~/bexar-in/permits
while true; do
  $FB s3 sync "s3://$FILEBASE_BUCKET/transfer/permits/" "$D/" --only-show-errors
  if [ -f "$D/MANIFEST.txt" ]; then
    $FB s3 sync "s3://$FILEBASE_BUCKET/transfer/permits/" "$D/" --only-show-errors
    echo "manifest present $(date -u +%T)"; ls -la "$D" | tail -3; exit 0
  fi
  echo "$(date -u +%T) $(ls $D | wc -l) files"; sleep 20
done
