#!/bin/bash
# usage: grab.sh url outfile
url="$1"; out="$2"
code=$(curl -sS -m 60 -L -A "Mozilla/5.0" -o "$out" -w "%{http_code}" "$url")
b=$(stat -c %s "$out"); s=$(sha256sum "$out"|cut -d' ' -f1)
jq -n --arg url "$url" --arg st "$code" --arg t "$(date -u +%FT%TZ)" --argjson b $b --arg s "$s" '{url:$url,method:"GET",params:{},http_status:($st|tonumber),captured_at:$t,bytes:$b,sha256:$s}' > "$out.receipt.json"
echo "$out $code $b $s"
