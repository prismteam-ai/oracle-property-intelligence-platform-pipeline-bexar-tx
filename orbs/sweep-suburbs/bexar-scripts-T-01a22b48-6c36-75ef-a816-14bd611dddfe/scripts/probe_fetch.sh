#!/bin/bash
# usage: probe_fetch.sh urls.txt outdir [delay]
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
out=$2; d=${3:-3}; mkdir -p "$out"
while read -r u; do
  [ -z "$u" ] && continue
  h=$(echo -n "$u" | sha1sum | cut -c1-10); b=$(basename "${u%%\?*}" | tr -c 'A-Za-z0-9._\n-' '_' | tail -c 80); f="${h}_${b}"
  st=$(curl -sL -A "$UA" -H 'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8' --max-time 180 -o "$out/$f" -w '%{http_code}' "$u")
  by=$(stat -c %s "$out/$f" 2>/dev/null || echo 0); sh=$(sha256sum "$out/$f" | cut -d' ' -f1)
  [ "$st" != "200" ] && { rm -f "$out/$f"; f=""; }
  printf '{"url":"%s","fetched_at_utc":"%s","status":%s,"bytes":%s,"sha256":"%s","file":"%s"}\n' "$u" "$(date -u +%FT%TZ)" "$st" "$by" "$sh" "$f" >> "$out/receipts.jsonl"
  echo "$st $by $f"
  sleep $d
done < "$1"
