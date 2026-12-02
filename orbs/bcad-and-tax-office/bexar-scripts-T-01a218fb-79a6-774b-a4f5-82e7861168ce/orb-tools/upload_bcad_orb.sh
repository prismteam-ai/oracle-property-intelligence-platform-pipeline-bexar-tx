#!/bin/bash
# Upload the bcad-orb tars to Filebase transfer/county2/bcad-orb/, verify sizes, then MANIFEST.txt last.
# Keys are read from ~/.config/bexar/filebase.env and never printed.
set -euo pipefail
U=/home/user/bexar-bcad/upload
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
export AWS_CONFIG_FILE=/tmp/aws-bcad-config
printf '[default]\ns3 =\n  max_concurrent_requests = 32\n  multipart_chunksize = 16MB\n  multipart_threshold = 16MB\n' > "$AWS_CONFIG_FILE"
DEST="s3://$FILEBASE_BUCKET/transfer/county2/bcad-orb/"
E=(--endpoint-url https://s3.filebase.com)
for f in "$U"/bcad-orb-*.tar; do
  n=$(basename "$f")
  for a in 1 2 3; do
    if aws s3 cp "$f" "$DEST$n" "${E[@]}" --only-show-errors 2>/tmp/up-err.txt; then break; fi
    echo "$n attempt $a failed: $(sed "s/$FILEBASE_BUCKET/<bucket>/g" /tmp/up-err.txt | tail -1)"; [ $a = 3 ] && exit 1; sleep 20
  done
  echo "$n uploaded"
done
aws s3 ls "$DEST" "${E[@]}" | awk '{print $4"\t"$3}' | sort > /tmp/remote.tsv
awk -F'\t' '{print $1"\t"$3}' "$U/parts.tsv" | sort > /tmp/local.tsv
if ! diff -q /tmp/local.tsv /tmp/remote.tsv; then echo "size mismatch"; diff /tmp/local.tsv /tmp/remote.tsv; exit 1; fi
cp "$U/parts.tsv" "$U/MANIFEST.txt"
aws s3 cp "$U/MANIFEST.txt" "${DEST}MANIFEST.txt" "${E[@]}" --only-show-errors
echo "MANIFEST uploaded"
rm -f "$AWS_CONFIG_FILE" /tmp/up-err.txt /tmp/remote.tsv /tmp/local.tsv
