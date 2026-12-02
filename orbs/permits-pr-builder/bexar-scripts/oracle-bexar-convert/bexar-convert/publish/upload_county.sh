#!/usr/bin/env bash
# Stage 2 for TX/bexar County: upload the validated CAR, then its tables, to Filebase (Kubo RPC), one at a time;
# retry a failed upload at 15, 30 and 60 minutes, then stop; read both roots back through public gateways.
# Credentials come from ~/.config/bexar/filebase.env (mode 600) and are never printed.
set -uo pipefail
OUT=${1:?run dir}; CLI=$HOME/bexar-data/bin/elephant-cli
export ELEPHANT_SCHEMA_CACHE_DIR=$HOME/bexar-data/converted/_work/schema-cache-live/finalize-county TOKIO_WORKER_THREADS=4
set -a; . "$HOME/.config/bexar/filebase.env"; set +a
ts() { date -u +%FT%TZ; }
up() {  # $1 input, $2 summary json
  local waits=(0 900 1800 3600) i
  for i in 0 1 2 3; do
    [ "${waits[$i]}" -gt 0 ] && { echo "$(ts) retry in ${waits[$i]} s"; sleep "${waits[$i]}"; }
    echo "$(ts) upload $1 (attempt $((i + 1)))"
    local t0=$(date +%s)
    if nice -n 10 "$CLI" upload "$1" --api https://rpc.filebase.io --timeout 1800 --output-json "$2" > "$2.log" 2>&1; then
      echo "$(ts) upload ok in $(( $(date +%s) - t0 )) s"; return 0
    fi
    echo "$(ts) upload failed after $(( $(date +%s) - t0 )) s: $(tail -3 "$2.log" | tr '\n' ' ' | cut -c1-300)"
  done
  return 1
}
readback() {  # $1 root
  local gw code
  for gw in https://ipfs.io https://dweb.link https://gateway.pinata.cloud https://ipfs.filebase.io; do
    code=$(curl -sS -m 120 -o /tmp/readback.$$ -w '%{http_code}' -H 'Accept: application/vnd.ipld.raw' "$gw/ipfs/$1?format=raw" 2>/dev/null)
    if [ "$code" = 200 ] && python3 -I -c "
import sys,hashlib,base64;b=open('/tmp/readback.$$','rb').read();c=sys.argv[1]
sys.exit(0 if 'b'+base64.b32encode(bytes([1,0xa9,2,0x12,0x20])+hashlib.sha256(b).digest()).decode().lower().rstrip('=')==c else 1)" "$1"; then
      echo "$(ts) readback $1 OK via $gw (bytes hash to the CID)"; rm -f /tmp/readback.$$; return 0
    fi
    echo "$(ts) readback $1 via $gw: HTTP $code"
  done
  rm -f /tmp/readback.$$; return 1
}
echo "$(ts) start"
up "$OUT/bexar-county.car" "$OUT/archive-upload.json" || { echo "$(ts) STOPPED: archive upload failed 4 times"; exit 1; }
up "$OUT/tables" "$OUT/tables-upload.json" || { echo "$(ts) STOPPED: tables upload failed 4 times"; exit 1; }
ROOT=$(python3 -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['hash']['root'])")
TROOT=$(python3 -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['export_tables']['root'])")
for w in 0 900 1800 3600; do
  [ $w -gt 0 ] && { echo "$(ts) readback retry in $w s"; sleep $w; }
  readback "$ROOT" && readback "$TROOT" && { echo "$(ts) DONE both roots read back"; exit 0; }
done
echo "$(ts) STOPPED: readback failed after 15/30/60 minute retries"; exit 1
