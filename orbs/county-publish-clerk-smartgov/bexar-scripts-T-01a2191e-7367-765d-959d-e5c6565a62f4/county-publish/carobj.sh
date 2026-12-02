#!/bin/bash
# Copy the run2 CAR to the Filebase bucket now, alongside upload_county.sh (same key stage2.sh uses).
OUT=$HOME/bexar-data/converted/_work/publish/county/run2; L=$HOME/bexar-data/carobj.log
[ -f ~/bexar-data/car-object.uploaded ] || [ -f ~/bexar-data/car-object.failed ] && exec sleep infinity
ROOT=$(python3 -I -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['hash']['root'])")
KEY="atlas/TX/bexar/county/$ROOT.car"
touch ~/bexar-data/car-object.inprogress
echo "$(date -u +%FT%TZ) copy -> $KEY" >>$L
for w in 0 900 1800 3600; do
  [ $w -gt 0 ] && { echo "$(date -u +%FT%TZ) retry in $w s" >>$L; sleep $w; }
  if ~/.local/bin/aws --version >/dev/null && bash -c 'set -a; . ~/.config/bexar/.secrets-filebase.env; set +a
     AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1 \
     ~/.local/bin/aws --endpoint-url https://s3.filebase.com s3 cp "$1" "s3://$FILEBASE_BUCKET/$2" --only-show-errors' _ "$OUT/bexar-county.car" "$KEY" >>$L 2>&1; then
    echo "$(date -u +%FT%TZ) copy ok" >>$L; touch ~/bexar-data/car-object.uploaded; rm -f ~/bexar-data/car-object.inprogress; exec sleep infinity
  fi
done
echo "$(date -u +%FT%TZ) copy FAILED 4 times" >>$L; touch ~/bexar-data/car-object.failed; rm -f ~/bexar-data/car-object.inprogress; exec sleep infinity
