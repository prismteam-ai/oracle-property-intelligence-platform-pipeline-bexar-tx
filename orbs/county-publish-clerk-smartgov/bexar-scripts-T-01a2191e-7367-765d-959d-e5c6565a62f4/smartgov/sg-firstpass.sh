#!/usr/bin/env bash
# First pass: SmartGov parcel search -> parcel detail for target streets. 1 worker, 4 s gaps,
# hard deadline, stops on any non-200. usage: sg-firstpass.sh <targets.csv> <outdir> <deadline-epoch>
set -u
T=$1; OUT=$2; DL=$3; mkdir -p "$OUT/pages"
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
declare -A BASE=([converse]=https://ci-converse-tx.smartgovcommunity.com [universal-city]=https://ci-universalcity-tx.smartgovcommunity.com)
for h in converse universal-city; do curl -s -c "$OUT/cj-$h" -A "$UA" -o /dev/null "${BASE[$h]}/Parcels/ParcelHome"; done
LOG="$OUT/requests.log"; n=0
tail -n +2 "$T" | while IFS=, read -r host stratum street ids; do
  [ "$(date +%s)" -ge "$DL" ] && { echo "deadline reached after $n targets"; break; }
  B=${BASE[$host]}; slug=$(echo "$host-$street" | tr ' /' '__')
  enc=$(python3 -I -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$street")
  sleep 4
  code=$(curl -s -b "$OUT/cj-$host" -A "$UA" -o "$OUT/pages/$slug.search.html" -w "%{http_code}" "$B/Parcels/ParcelSearch?query=$enc&_conv=1")
  echo "$(date -u +%FT%TZ) search $code $host $street" >> "$LOG"
  [ "$code" != 200 ] && { echo "BLOCK: search HTTP $code at $street"; exit 5; }
  g=$(grep -oE "Detail/[0-9a-f-]{36}" "$OUT/pages/$slug.search.html" | head -1 | cut -d/ -f2)
  [ -z "$g" ] && { echo "$host,$stratum,$street,$ids,," >> "$OUT/index.csv"; n=$((n+1)); continue; }
  sleep 4
  url="$B/Parcels/ParcelDetail/Index/$g?_conv=1"
  code=$(curl -s -b "$OUT/cj-$host" -A "$UA" -o "$OUT/pages/$slug.detail.html" -w "%{http_code}" "$url")
  echo "$(date -u +%FT%TZ) detail $code $host $street" >> "$LOG"
  [ "$code" != 200 ] && { echo "BLOCK: detail HTTP $code at $street"; exit 5; }
  sha=$(sha256sum "$OUT/pages/$slug.detail.html" | cut -d' ' -f1)
  printf '{"url":"%s","query":"%s","http_status":%s,"captured_at":"%s","sha256":"%s"}\n' "$url" "$street" "$code" "$(date -u +%FT%TZ)" "$sha" > "$OUT/pages/$slug.detail.receipt.json"
  echo "$host,$stratum,$street,$ids,$g,pages/$slug.detail.html" >> "$OUT/index.csv"
  n=$((n+1))
done
