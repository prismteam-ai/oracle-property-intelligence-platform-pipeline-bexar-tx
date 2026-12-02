#!/bin/bash
# usage: cg_fetch.sh outdir  (reads lines "id|name|how" on stdin)
out="$1"
while IFS='|' read -r id name how; do
  url="https://05ec3330-f478-43a0-b219-f04eae2f808d.filesusr.com/ugd/80f3e6_${id}.pdf"
  f="$out/$name.pdf"
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  code=$(curl -sS -A "Mozilla/5.0" -o "$f" -w '%{http_code}' "$url")
  bytes=$(stat -c %s "$f"); sha=$(sha256sum "$f" | cut -d' ' -f1)
  magic=$(head -c 5 "$f")
  jq -n --arg url "$url" --arg ts "$ts" --argjson st "$code" --argjson b "$bytes" --arg sha "$sha" --arg how "$how" \
   '{url:$url,captured_at:$ts,http_status:$st,bytes:$b,sha256:$sha,egress:"gcp-oregon-direct",file_id_found_via:$how}' > "$f.receipt.json"
  echo "$name $code $bytes $magic"
  if [ "$code" != 200 ] || [ "$magic" != "%PDF-" ]; then echo "STOP: non-200 or non-PDF"; exit 1; fi
  sleep 2
done
