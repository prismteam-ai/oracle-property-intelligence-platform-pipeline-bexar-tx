#!/bin/bash
# Upload of the local run2 CAR (server-side copy >5 GB fails on Filebase) to <root>.import.car with x-amz-meta-import: car,
# so Filebase unpacks and pins the DAG; the original .car object (file CID = car field) is untouched.
L=$HOME/bexar-data/import-car.log; R=baguqeeraqkoxejunzj6ueh6cyuosqa5t6zkc2fi4vly5py7a526tbeas75za; K=atlas/TX/bexar/county
[ -f ~/bexar-data/import-car.copied ] && exec sleep infinity
set -a; . ~/.config/bexar/.secrets-filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com"
echo "$(date -u +%FT%TZ) copy start" >>$L
if $A s3 cp "$HOME/bexar-data/converted/_work/publish/county/run2/bexar-county.car" "s3://$FILEBASE_BUCKET/$K/$R.import.car" --metadata import=car --only-show-errors 2>&1 | sed -E 's#https?://[^ ]+#<url>#g' >>$L; then
  echo "$(date -u +%FT%TZ) copy exit ${PIPESTATUS[0]}" >>$L
fi
$A s3api head-object --bucket "$FILEBASE_BUCKET" --key "$K/$R.import.car" --query '{M:Metadata,L:ContentLength}' >>$L 2>&1
touch ~/bexar-data/import-car.copied; exec sleep infinity
