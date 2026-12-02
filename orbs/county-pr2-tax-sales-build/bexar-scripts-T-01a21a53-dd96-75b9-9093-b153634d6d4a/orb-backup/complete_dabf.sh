#!/bin/bash
# Complete the existing multipart upload dabf6284 (same UploadId, same parts). Never aborts, never re-uploads.
set -u
S3=/home/user/workspace/.amp/in/orb-backup/s3.sh
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_MAX_ATTEMPTS=1 AWS_RETRY_MODE=standard
K=atlas/TX/bexar/county/bexar-county-pr2b.import.car
ID=dabf6284-f5d5-4ed8-a98d-e93d2d93331d
W=/tmp/complete-dabf; mkdir -p $W
$S3 s3api list-parts --bucket "$FILEBASE_BUCKET" --key "$K" --upload-id "$ID" --max-items 1000 \
  --query '{Parts: Parts[].{PartNumber: PartNumber, ETag: ETag}}' > $W/parts.json || { echo "list-parts failed"; exit 1; }
echo "parts: $(python3 -c "import json;print(len(json.load(open('$W/parts.json'))['Parts']))")"
wait=5
for attempt in 1 2 3 4 5 6 7 8; do
  echo "attempt $attempt at $(date -u +%H:%M:%SZ)"
  out=$($S3 --cli-read-timeout 1800 --cli-connect-timeout 60 s3api complete-multipart-upload --bucket "$FILEBASE_BUCKET" --key "$K" \
        --upload-id "$ID" --multipart-upload file://$W/parts.json 2>&1); rc=$?
  echo "rc=$rc $(echo "$out" | tr '\n' ' ' | cut -c1-400)"
  [ $rc -eq 0 ] && { echo COMPLETED; exit 0; }
  echo "$out" | grep -qE 'ServiceUnavailable|InternalError|SlowDown|50[0234]|timed out|Read timeout|Connection' || { echo FINAL; exit 2; }
  [ $attempt -lt 8 ] && { echo "sleep $wait"; sleep $wait; wait=$(( wait*2 > 120 ? 120 : wait*2 )); }
done
echo GAVE_UP; exit 3
