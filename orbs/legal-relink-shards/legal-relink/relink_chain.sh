#!/usr/bin/env bash
# After the shard C watchdog exits: if C is complete, pack+upload C, then run shard A2 sequentially
# (never alongside C), then pack+upload A2. Stops if any shard is incomplete.
set -uo pipefail
R=/home/user/relink; W=$R/work; WD=/home/user/workspace/repo/.amp/in/orb-backup/relink_watchdog.py
ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
rows() { [ -f "$W/$1/data/raw_full.jsonl" ] && grep -c . "$W/$1/data/raw_full.jsonl" || echo 0; }
jobs() { grep -c . "$W/$1/data/jobs.jsonl"; }
pack_upload() {  # $1 shard dir name, $2 output tgz name
  tar czf "$R/$2" -C "$W" "$1/data/raw_full.jsonl" "$1/data/receipts_full.jsonl" || return 1
  AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" \
    "$R/venv/bin/aws" --endpoint-url https://s3.filebase.com --region us-east-1 \
    s3 cp "$R/$2" s3://elephant-oracle-county-repair/transfer/ || return 1
  echo "$(ts) CHAIN uploaded $2 sha256 $(sha256sum "$R/$2" | cut -d' ' -f1) rows $(rows "$1")"
}
while pgrep -f "relink_watchdog.py .*work/shardC" >/dev/null; do sleep 30; done
echo "$(ts) CHAIN shardC watchdog exited; rows $(rows shardC)/$(jobs shardC)"
[ "$(rows shardC)" -ge "$(jobs shardC)" ] || { echo "$(ts) CHAIN shardC incomplete; not starting A2"; exit 1; }
pack_upload shardC legal-relink-shardC-out.tgz || { echo "$(ts) CHAIN shardC upload failed"; exit 1; }
echo "$(ts) CHAIN starting shardA2"
"$R/venv/bin/python" -I "$WD" "$R/venv/bin/python" "$W/shardA2" 2>&1 | tee -a "$R/runA2.log"
[ "$(rows shardA2)" -ge "$(jobs shardA2)" ] || { echo "$(ts) CHAIN shardA2 incomplete ($(rows shardA2))"; exit 1; }
pack_upload shardA2 legal-relink-shardA2-out.tgz || { echo "$(ts) CHAIN shardA2 upload failed"; exit 1; }
echo "$(ts) CHAIN ALL DONE"
