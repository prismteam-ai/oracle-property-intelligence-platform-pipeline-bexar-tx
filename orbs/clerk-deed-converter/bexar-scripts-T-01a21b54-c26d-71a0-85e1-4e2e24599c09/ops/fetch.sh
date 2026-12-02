#!/bin/bash
# fetch.sh <s3-prefix-under-bucket> <localdir> <name> <sha256>: download one object via presigned URL + curl, verify, retry.
set -u
FB=/home/user/workspace/.amp/in/orb-backup/fb.sh
B=$(. ~/.config/bexar/filebase.env; echo $FILEBASE_BUCKET)
pre=$1 dir=$2 name=$3 sha=$4
ok() { [ -f "$dir/$name" ] && [ "$(sha256sum "$dir/$name" | cut -d' ' -f1)" = "$sha" ]; }
if ok; then echo "OK $name (cached)"; exit 0; fi
for i in 1 2 3 4 5 6 7 8; do
  url=$("$FB" s3 presign "s3://$B/$pre/$name" --expires-in 3600)
  curl -sS -f -C - --speed-limit 50000 --speed-time 30 --retry 5 --retry-all-errors -o "$dir/$name.part" "$url" 2>>/tmp/fetch.err
  if [ -f "$dir/$name.part" ] && [ "$(sha256sum "$dir/$name.part" | cut -d' ' -f1)" = "$sha" ]; then mv "$dir/$name.part" "$dir/$name"; echo "OK $name try$i"; exit 0; fi
  sz=$(stat -c %s "$dir/$name.part" 2>/dev/null || echo 0)
  echo "retry $name try$i size=$sz" >> /tmp/fetch.err
  sleep 3
done
echo "FAIL $name"; exit 1
