#!/bin/bash
# Start (or resume) the County-gap capture: BCAD accounts not yet published in Atlas
# (account-list/in-list-not-published.txt), before the main run, in parallel with it.
# Same mode and layout as the main run (light, parallel years, captures/<id[-3:]>/<id>.zip);
# own files: capture-run-gap.lock, progress-gap.json, receipts-gap.jsonl, failed-gap.jsonl,
# backoff-gap.jsonl. Home exit: a spare Mullvad exit (bridge from start-bridges.sh), checked
# through am.i.mullvad.net at start; failover to GAP_SPARE; retried every 30 min.
#   Workers: the 5-minute controller from GAP_WORKERS (32), +8 per clean window up to GAP_CAP (64),
#   floor GAP_FLOOR (16). It tolerates 1-2 errors in a window (holds); 3+ drop it back to 32 and hold
#   15 min. The main run gives way first: while this run holds capture-run-gap.lock the main run's
#   ceiling is 32 and it drops on any error (start-capture.sh). GAP_HOME; GAP_SPARE
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${DATA:-$HOME/bexar-data/bcad}"
GAP_IDS="${GAP_IDS:-$DATA/account-list/in-list-not-published.txt}"
GAP_WORKERS="${GAP_WORKERS:-40}"
GAP_FLOOR="${GAP_FLOOR:-16}"
GAP_CAP="${GAP_CAP:-96}"
GAP_HOME="${GAP_HOME:-chi=127.0.0.1:18082}"
GAP_SPARE="${GAP_SPARE:-sea=127.0.0.1:18084}"
if pgrep -f "capture_http\.py full .*--tag gap" >/dev/null; then echo "gap run already running"; exit 1; fi
cd "$DATA"
pid=$(python3 -I "$HERE/run_detached.py" "$DATA/capture-gap.log" caffeinate -is python3 -I "$HERE/capture_http.py" full \
      "$DATA/account-list/accounts.csv" "$DATA" --tag gap --only "$GAP_IDS" --mode light --parallel-years \
      --adaptive --workers "$GAP_WORKERS" --adapt-cap "$GAP_CAP" --adapt-floor "$GAP_FLOOR" --adapt-step 8 --tolerate 2 \
      --base-p50 0.85 --home "$GAP_HOME" --spare "$GAP_SPARE")
sleep 3
echo "started gap run: $(pgrep -f "capture_http\.py full .*--tag gap" | tr '\n' ' ')  progress: $DATA/progress-gap.json"
