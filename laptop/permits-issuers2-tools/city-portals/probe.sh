#!/bin/bash
# usage: probe.sh hosts.txt  -> prints code time size final_url per url; 2s gap
while read -r u; do
  [ -z "$u" ] && continue
  r=$(curl -sS -L --max-redirs 5 -m 20 -o /tmp/cp_probe_body -w '%{http_code} %{time_total} %{size_download} %{url_effective}' -A 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36' "$u" 2>&1 | tail -1)
  t=$(grep -o -i '<title>[^<]*' /tmp/cp_probe_body 2>/dev/null | head -1 | cut -c8-80)
  echo "$u | $r | $t"
  sleep 2
done < "$1"
