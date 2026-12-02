#!/usr/bin/env bash
# Probe SmartGov anonymous parcel search -> parcel detail application list. One worker, spaced.
# usage: sg-parcel-probe.sh <base-url> <outdir> "<street1 prefix>" ...
set -u
B=$1; OUT=$2; shift 2; mkdir -p "$OUT"
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
CJ="$OUT/cj"; curl -s -c "$CJ" -A "$UA" -o /dev/null "$B/Parcels/ParcelHome"
for q in "$@"; do
  sleep 4
  slug=$(echo "$q" | tr ' ' '_')
  enc=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$q")
  code=$(curl -s -b "$CJ" -A "$UA" -o "$OUT/$slug.search.html" -w "%{http_code}" "$B/Parcels/ParcelSearch?query=$enc&_conv=1")
  [ "$code" != 200 ] && { echo "$q search HTTP $code - stopping"; exit 5; }
  g=$(grep -oE "Detail/[0-9a-f-]{36}" "$OUT/$slug.search.html" | head -1 | cut -d/ -f2)
  [ -z "$g" ] && { echo "$q: no parcel"; continue; }
  sleep 4
  url="$B/Parcels/ParcelDetail/Index/$g?_conv=1"
  code=$(curl -s -b "$CJ" -A "$UA" -o "$OUT/$slug.detail.html" -w "%{http_code}" "$url")
  [ "$code" != 200 ] && { echo "$q detail HTTP $code - stopping"; exit 5; }
  sha=$(sha256sum "$OUT/$slug.detail.html" | cut -d' ' -f1)
  printf '{"url":"%s","query":"%s","http_status":%s,"captured_at":"%s","sha256":"%s"}\n' "$url" "$q" "$code" "$(date -u +%FT%TZ)" "$sha" > "$OUT/$slug.detail.receipt.json"
  dates=$(sed 's/<[^>]*>/\n/g' "$OUT/$slug.detail.html" | grep -oE 'Submitted: [0-9/]+' | sort -u | tr '\n' ' ')
  echo "$q | parcel $g | $dates"
done
