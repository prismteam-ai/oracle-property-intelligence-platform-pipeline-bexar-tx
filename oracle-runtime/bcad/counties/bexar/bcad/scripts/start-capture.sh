#!/bin/bash
# Start (or resume) the full BCAD capture, detached in its own session. Finished accounts are skipped.
# Default: the keep-alive client (capture_http.py) in light mode on the direct tunnel at 32 workers,
# stepping down 32 -> 24 -> 16 on refusals, failing over to a spare Mullvad exit (bridges from
# start-bridges.sh) if the direct address stays refused for 10 min, back to direct every 30 min.
#   DATA, MODE (light|full), SPARES ("sea=127.0.0.1:18084 txc=127.0.0.1:18083 chi=127.0.0.1:18082")
#   ADAPTIVE=1 (default): start at WORKERS (32) and let the 5-minute controller move it by 8 (16..96);
#   ADAPTIVE=0: fixed STEPS (32,24,16) stepping down on refusals.
#   ENGINE=cli runs the old capture.py with EXITS (see capture.py); only one capture can hold DATA.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${DATA:-$HOME/bexar-data/bcad}"
MODE="${MODE:-light}"
STEPS="${STEPS:-32,24,16}"
ADAPTIVE="${ADAPTIVE:-1}"
WORKERS="${WORKERS:-40}"
# Parallel rest-year calls (trial D, 1.65x) put ~2.3 requests in flight per worker, so the worker cap is
# 64 (~150 requests in flight) and the controller's p50 baseline is D's own 32-worker p50 (0.744 s).
PARALLEL_YEARS="${PARALLEL_YEARS:-1}"
CAP="${CAP:-96}"
BASE_P50="${BASE_P50:-0.744}"
SPARES="${SPARES:-sea=127.0.0.1:18084}"
if pgrep -f "capture(_http)?\.py full .*$DATA" | xargs -I{} ps -o command= -p {} 2>/dev/null | grep -v -- "--tag" | grep -q .; then echo "already running: $(pgrep -f "capture(_http)?\.py full .*$DATA" | tr '\n' ' ')"; exit 1; fi
cd "$DATA"
if [ "${ENGINE:-http}" = cli ]; then
  CLI="${CLI:-$HOME/bexar-data/bin/elephant-cli}"; EXITS="${EXITS:-direct=direct:32}"
  args=(); for e in $EXITS; do args+=(--exit "$e"); done
  pid=$(python3 -I "$HERE/run_detached.py" "$DATA/capture.log" caffeinate -is python3 -I "$HERE/capture.py" full \
        "$DATA/account-list/accounts.csv" "$DATA" "$CLI" "${args[@]}")
else
  if [ "$ADAPTIVE" = 1 ]; then args=(--mode "$MODE" --adaptive --workers "$WORKERS" --adapt-cap "$CAP" --base-p50 "$BASE_P50"); else args=(--mode "$MODE" --steps "$STEPS"); fi
  if [ "$PARALLEL_YEARS" = 1 ]; then args+=(--parallel-years); fi
  # County-gap accounts go last and are left to the gap run (start-gap.sh) while it holds its lock.
  GAP_IDS="${GAP_IDS:-$DATA/account-list/in-list-not-published.txt}"
  # While the gap run is alive this run's ceiling is YIELD_CAP (32); back to CAP (64) when it finishes.
  # Shares owned by other runs (gap, share-<tag>): skipped while that run holds its lock, taken
  # here if it is gone. No yield ceiling: each run adapts to its own errors and latency.
  if [ -f "$GAP_IDS" ]; then args+=(--defer-to "$GAP_IDS=capture-run-gap.lock"); fi
  for f in "$DATA"/account-list/share-*.txt; do
    t=$(basename "$f" .txt); t=${t#share-}
    [ "$t" = direct ] || args+=(--defer-to "$f=capture-run-$t.lock")
  done
  for s in $SPARES; do args+=(--spare "$s"); done
  pid=$(python3 -I "$HERE/run_detached.py" "$DATA/capture.log" caffeinate -is python3 -I "$HERE/capture_http.py" full \
        "$DATA/account-list/accounts.csv" "$DATA" "${args[@]}")
fi
sleep 3
echo "started: $(pgrep -f "capture(_http)?\.py full .*$DATA" | tr '\n' ' ')  progress: $DATA/progress.json"
