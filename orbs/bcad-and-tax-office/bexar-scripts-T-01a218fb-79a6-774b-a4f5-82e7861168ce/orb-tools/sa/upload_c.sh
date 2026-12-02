#!/bin/bash
# Upload the rule (c) export + README to Filebase transfer/sa-legacy-c/, then verify sizes and sha256 by re-download.
# Keys are read from ~/.config/bexar/filebase.env and never printed.
set -euo pipefail
X=/home/user/workspace/sa-unmatched/export
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
DEST="s3://$FILEBASE_BUCKET/transfer/sa-legacy-c/"
E=(--endpoint-url https://s3.filebase.com --only-show-errors)
for n in links-c-nozip.jsonl.gz README.md; do
  aws s3 cp "$X/$n" "$DEST$n" "${E[@]}" 2>/tmp/up-err.txt || { sed "s/$FILEBASE_BUCKET/<bucket>/g" /tmp/up-err.txt | tail -2; exit 1; }
done
rm -rf /tmp/sa-c-check && mkdir /tmp/sa-c-check
for n in links-c-nozip.jsonl.gz README.md; do
  aws s3 cp "$DEST$n" "/tmp/sa-c-check/$n" "${E[@]}"
  echo "$n local=$(sha256sum < "$X/$n" | cut -c1-64) remote=$(sha256sum < "/tmp/sa-c-check/$n" | cut -c1-64) bytes=$(stat -c %s "/tmp/sa-c-check/$n")"
done
rm -rf /tmp/sa-c-check /tmp/up-err.txt
