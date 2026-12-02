#!/bin/bash
# usage: sample.sh <outdir> <url>...   fetch with 2s gap, stop on non-200, extract text
out=$1; shift; mkdir -p "$out"
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
PY=~/bexar-data/permits-issuers2-tools/paper-small/.venv/bin/python
T=~/bexar-data/permits-issuers2-tools/paper-small/pdftxt.py
for u in "$@"; do
  enc=$(printf '%s' "$u" | sed 's/ /%20/g; s/&amp;/\&/g; s/&/%26/g; s/?t=/?t=/')
  # keep query '&' for real queries? our urls have & only in paths here
  f="$out/$(printf '%s' "$u" | md5 -q | cut -c1-10).pdf"
  code=$(curl -sS -L -m 90 -A "$UA" -o "$f" -w '%{http_code}' "$enc")
  echo "$code $(stat -f%z "$f" 2>/dev/null) $u"
  if [ "$code" != "200" ]; then echo "STOP non-200"; exit 3; fi
  head -c 5 "$f" | grep -q '%PDF' && $PY -I $T "$f" > "${f%.pdf}.txt"
  sleep 2
done
