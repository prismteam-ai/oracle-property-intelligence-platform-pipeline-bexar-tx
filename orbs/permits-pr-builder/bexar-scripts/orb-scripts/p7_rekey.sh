#!/bin/bash
# Part 7 final: re-key the #236 group (converted9 pi-pr6/group, built on schema-cache-pinned keys) onto the live manifest 6e5202cf.
# Proof root (old-key hash) must equal the #236 root baguqeerauh3or7gg5ihjtivqrw36wne3frw5obcpuo3xkg763gvdkoxgxkra.
W=~/bexar-data/converted10/_work; P=~/code/oracle-bexar-convert/bexar-convert/publish
mkdir -p $W/publish; rm -rf $W/publish/published-pi236
s=$(date +%s)
cd /tmp && BEXAR_SCHEMA_CACHE=~/bexar-data/converted/_work/schema-cache-6e5202cf ~/bexar-data/venv/bin/python -I $P/published_from_group.py \
  --rekey-from ~/bexar-data/converted/_work/schema-cache-pinned ~/bexar-data/converted9/publish/pi-pr6/group $W/publish/published-pi236 > $W/rekey7.log 2>&1
echo "exit $? seconds $(( $(date +%s) - s ))" > $W/rekey7.exit
