#!/usr/bin/env bash
# usage: fetch.sh <city> <name> <url>   -> saves raw/<city>/<name>.pdf and appends receipt
set -u
city=$1; name=$2; url=$3
base=${RAW_DIR:-./raw}/$city
mkdir -p "$base"
out="$base/$name.pdf"
if [ -s "$out" ]; then echo "cached $out"; exit 0; fi
ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
code=$(curl -sL -A 'Mozilla/5.0 (public-records research; permit coverage)' --max-time 180 -o "$out" -w '%{http_code}' "$url")
sha=$(sha256sum "$out" | cut -d' ' -f1)
size=$(stat -c %s "$out")
printf '%s,%s,%s,%s,%s,%s\n' "$name" "$url" "$ts" "$code" "$sha" "$size" >> "$base/receipts.csv"
echo "$code $size $out"
sleep 2
