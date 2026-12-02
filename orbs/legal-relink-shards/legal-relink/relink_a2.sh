#!/usr/bin/env bash
# Run shard A2 under the slow-pause watchdog, then pack and upload it if complete.
set -uo pipefail
R=/home/user/relink; W=$R/work; WD=/home/user/workspace/repo/.amp/in/orb-backup/relink_watchdog.py
ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
rows() { grep -c . "$W/shardA2/data/raw_full.jsonl"; }
main() {
"$R/venv/bin/python" -I "$WD" "$R/venv/bin/python" "$W/shardA2" >> "$R/runA2.log" 2>&1
[ "$(rows)" -ge "$(grep -c . "$W/shardA2/data/jobs.jsonl")" ] || { echo "$(ts) CHAIN shardA2 incomplete ($(rows))"; return 1; }
tar czf "$R/legal-relink-shardA2-out.tgz" -C "$W" shardA2/data/raw_full.jsonl shardA2/data/receipts_full.jsonl &&
AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" \
  "$R/venv/bin/aws" --endpoint-url https://s3.filebase.com --region us-east-1 \
  s3 cp "$R/legal-relink-shardA2-out.tgz" s3://elephant-oracle-county-repair/transfer/ ||
  { echo "$(ts) CHAIN shardA2 upload failed"; return 1; }
echo "$(ts) CHAIN uploaded legal-relink-shardA2-out.tgz sha256 $(sha256sum "$R/legal-relink-shardA2-out.tgz" | cut -d' ' -f1) rows $(rows)"
echo "$(ts) CHAIN ALL DONE"
}
# Keep the service alive after finishing or a final stop, so it is never restarted.
main 2>&1 | tee -a "$R/chain.log"
exec sleep infinity
