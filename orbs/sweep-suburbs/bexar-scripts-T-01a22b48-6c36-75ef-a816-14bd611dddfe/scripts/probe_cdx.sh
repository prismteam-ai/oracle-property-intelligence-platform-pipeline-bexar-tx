#!/bin/bash
# usage: probe_cdx.sh outdir pattern...
out=$1; shift; mkdir -p $out
for q in "$@"; do
  f="$out/$(echo "$q" | tr '/*:' '___').json"
  for a in 1 2 3; do
    st=$(curl -s --max-time 120 "https://web.archive.org/cdx/search/cdx?url=$q&output=json&fl=original,timestamp,statuscode,mimetype&collapse=urlkey" -o "$f" -w '%{http_code}')
    echo "$q try$a $st $(stat -c %s $f)"; [ "$st" = 200 ] && break; sleep 10
  done; sleep 3
done
