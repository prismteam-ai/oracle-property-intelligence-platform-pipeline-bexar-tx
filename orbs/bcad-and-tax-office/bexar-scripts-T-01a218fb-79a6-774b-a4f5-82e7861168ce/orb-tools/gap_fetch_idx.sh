#!/bin/bash
# Fetch #199 CountyIndex shards (dag-json) from the Filebase IPFS gateway, 1 worker; receipt per shard.
cd "$1"
python3 -I -c "import json;[print(s['/']) for s in json.load(open('root.json'))['shards']]" | nl -v0 | while read i s; do
  [ -s s$i.json ] && [ $i -gt 0 ] && continue
  code=$(curl -s --max-time 120 -o s$i.json -w '%{http_code}' "https://ipfs.filebase.io/ipfs/$s?format=dag-json")
  echo "{\"shard\":$i,\"cid\":\"$s\",\"http\":$code,\"bytes\":$(stat -c %s s$i.json),\"sha256\":\"$(sha256sum s$i.json|cut -c1-64)\"}" >> receipts.jsonl
  [ "$code" = 200 ] || { echo "stop: shard $i http $code"; exit 1; }
done
echo done
