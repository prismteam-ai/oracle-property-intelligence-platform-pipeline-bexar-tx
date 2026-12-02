#!/bin/bash
# Download one Filebase object in 8 MiB ranges, 12 at a time, each range retried until complete.
# Usage: dl_ranges.sh <key> <out-file>. Keys are read from ~/.config/bexar/filebase.env, never printed.
set -uo pipefail
KEY=$1; OUT=$2; P=$OUT.parts; mkdir -p "$P"
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
export KEY P FILEBASE_BUCKET
SIZE=$(aws s3api head-object --bucket "$FILEBASE_BUCKET" --key "$KEY" --endpoint-url https://s3.filebase.com --query ContentLength --output text)
CH=$((8*1024*1024)); N=$(( (SIZE + CH - 1) / CH ))
cat > "$P/one.sh" <<'EOF'
i=$1; s=$2; e=$3; want=$((e-s+1))
for a in 1 2 3 4 5 6 7 8; do
  [ -f "$P/$i" ] && [ "$(stat -c %s "$P/$i")" = "$want" ] && exit 0
  timeout 300 aws s3api get-object --bucket "$FILEBASE_BUCKET" --key "$KEY" --range "bytes=$s-$e" \
    --endpoint-url https://s3.filebase.com "$P/$i.tmp" >/dev/null 2>>"$P/err.log" && mv "$P/$i.tmp" "$P/$i"
done
exit 1
EOF
for i in $(seq 0 $((N-1))); do s=$((i*CH)); e=$((s+CH-1)); [ $e -ge $SIZE ] && e=$((SIZE-1)); echo "$i $s $e"; done \
  | xargs -P 12 -L 1 bash "$P/one.sh"
for i in $(seq 0 $((N-1))); do cat "$P/$i"; done > "$OUT"
if [ "$(stat -c %s "$OUT")" = "$SIZE" ]; then rm -rf "$P"; echo "ok $SIZE"; else echo incomplete; sed "s/$FILEBASE_BUCKET/<bucket>/g" "$P/err.log" | tail -3; fi
