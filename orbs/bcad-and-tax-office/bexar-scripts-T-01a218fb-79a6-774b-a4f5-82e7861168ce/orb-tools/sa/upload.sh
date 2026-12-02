#!/bin/bash
# Upload files to Filebase transfer/<prefix>/ and verify sha256 by re-download. Keys from ~/.config/bexar/filebase.env, never printed.
# Usage: upload.sh <prefix> <local-file>[=<remote-name>] ...
set -euo pipefail
P=$1; shift
[ -f ~/.config/bexar/filebase.env ] && { set -a; . ~/.config/bexar/filebase.env; set +a; }
: "${FILEBASE_ACCESS_KEY:?}" "${FILEBASE_SECRET_KEY:?}" "${FILEBASE_BUCKET:?}"
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
DEST="s3://$FILEBASE_BUCKET/transfer/$P/"
E=(--endpoint-url https://s3.filebase.com --only-show-errors)
T=$(mktemp -d)
for a in "$@"; do
  f=${a%%=*}; n=${a#*=}; [ "$n" = "$a" ] && n=$(basename "$f")
  aws s3 cp "$f" "$DEST$n" "${E[@]}" 2>"$T/err" || { sed "s/$FILEBASE_BUCKET/<bucket>/g" "$T/err" | tail -2; exit 1; }
  aws s3 cp "$DEST$n" "$T/$n" "${E[@]}"
  echo "transfer/$P/$n local=$(sha256sum < "$f" | cut -c1-64) remote=$(sha256sum < "$T/$n" | cut -c1-64) bytes=$(stat -c %s "$T/$n")"
done
rm -rf "$T"
