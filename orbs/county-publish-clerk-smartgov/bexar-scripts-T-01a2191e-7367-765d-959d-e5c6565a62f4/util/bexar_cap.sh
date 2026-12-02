#!/bin/bash
# usage: bexar_cap.sh <outfile> <url> [extra curl args]
out=$1; url=$2; shift 2
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
st=$(curl -s -m 40 -A "$UA" -o "$out" -w "%{http_code}" "$@" "$url")
ts=$(date -u +%Y-%m-%dT%H:%M:%SZ); b=$(stat -c %s "$out"); h=$(sha256sum "$out"|cut -d' ' -f1)
jq -n --arg url "$url" --arg st "$st" --arg ts "$ts" --argjson b $b --arg h "$h" '{url:$url,method:"GET",query_params:null,http_status:($st|tonumber),captured_at:$ts,bytes:$b,sha256:$h}' > "$out.receipt.json"
echo "$st $b $h $out"
