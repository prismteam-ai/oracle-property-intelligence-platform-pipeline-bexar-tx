#!/bin/bash
# fetch.sh <bhtx.gov url (unencoded ok)> <outfile> : resolves revize redirect, polite 2.5s pacing
u="$1"; o="$2"
[ -s "$o" ] && head -c 4 "$o" | grep -q '%PDF' && { echo "cached $o"; exit 0; }
p="${u#https://bhtx.gov/}"; p="${p%%\?*}"
enc=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$p")
sleep 2.5
curl -sS -m 300 -A "Mozilla/5.0" "https://cms3.revize.com/revize/balcones/$enc" -o "$o" -w "%{http_code} %{size_download} $o\n"
