#!/bin/bash
# Start (or resume) a share run: one exit, one share of the main run's accounts.
#   start-share.sh <tag> <exit-name>=127.0.0.1:<bridge-port>   (share list: account-list/share-<tag>.txt)
# Same mode and layout as the main run; own lock/progress/failed/backoff files (-<tag>); appends to
# the shared receipts.jsonl under its flock. The main run defers this share to capture-run-<tag>.lock
# and takes any leftovers if this run is gone. The exit is checked through am.i.mullvad.net at start.
#   WORKERS (40), CAP (96), FLOOR (16), SPARE (sea=127.0.0.1:18084)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${DATA:-$HOME/bexar-data/bcad}"
TAG="$1"; HOME_EXIT="$2"
IDS="$DATA/account-list/share-$TAG.txt"
[ -f "$IDS" ] || { echo "no share list $IDS"; exit 1; }
if pgrep -f "capture_http\.py full .*--tag $TAG " >/dev/null; then echo "$TAG run already running"; exit 1; fi
cd "$DATA"
pid=$(python3 -I "$HERE/run_detached.py" "$DATA/capture-$TAG.log" caffeinate -is python3 -I "$HERE/capture_http.py" full \
      "$DATA/account-list/accounts.csv" "$DATA" --tag "$TAG" --only "$IDS" --mode light --parallel-years \
      --adaptive --workers "${WORKERS:-40}" --adapt-cap "${CAP:-96}" --adapt-floor "${FLOOR:-16}" --adapt-step 8 \
      --base-p50 "${BASE_P50:-0.85}" --home "$HOME_EXIT" --spare "${SPARE:-sea=127.0.0.1:18084}")
sleep 3
echo "started $TAG run: $(pgrep -f "capture_http\.py full .*--tag $TAG " | tr '\n' ' ')  progress: $DATA/progress-$TAG.json"
