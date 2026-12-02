#!/bin/bash
# Fetch transfer/county2/bcad-laptop/ parts that are missing or incomplete; keys never printed.
set -uo pipefail
D=/home/user/bexar-bcad/laptop-bundle
cd "$D" || exit 1
rm -f bcad-laptop.tar.part*.*   # partial temp files from the killed run
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
export AWS_CONFIG_FILE=/tmp/aws-dl-config AWS_MAX_ATTEMPTS=10 AWS_RETRY_MODE=adaptive
printf '[default]\ns3 =\n  max_concurrent_requests = 48\n  multipart_chunksize = 8MB\n  multipart_threshold = 8MB\n' > "$AWS_CONFIG_FILE"
SRC="s3://$FILEBASE_BUCKET/transfer/county2/bcad-laptop/"
for round in 1 2 3; do
  aws s3 sync "$SRC" . --endpoint-url https://s3.filebase.com --only-show-errors --cli-read-timeout 60 2>&1 | sed "s/$FILEBASE_BUCKET/<bucket>/g" | tail -3
  rm -f bcad-laptop.tar.part*.*
  if sha256sum --quiet -c <(awk -F'\t' '{print $2"  "$1}' MANIFEST.txt) 2>/dev/null; then echo "all parts OK"; break; fi
  echo "round $round incomplete"
done
rm -f "$AWS_CONFIG_FILE"
