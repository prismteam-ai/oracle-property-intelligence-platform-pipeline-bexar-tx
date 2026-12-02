#!/bin/bash
# Start (or resume) the full BCAD capture, detached in its own session. Finished accounts are skipped.
#   DATA     output root            (default ~/bexar-data/bcad)
#   CLI      Elephant CLI 2 binary  (default ~/bexar-data/bin/elephant-cli; keep it out of /tmp)
#   EXITS    space-separated --exit specs (default "direct=direct:32"); proxies need start-bridges.sh
#            e.g. EXITS="direct=direct:32 mkc=http://127.0.0.1:18081:8 chi=http://127.0.0.1:18082:8 txc=http://127.0.0.1:18083:8"
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${DATA:-$HOME/bexar-data/bcad}"
CLI="${CLI:-$HOME/bexar-data/bin/elephant-cli}"
EXITS="${EXITS:-direct=direct:32}"
if pgrep -f "capture.py full .*$DATA" >/dev/null; then echo "already running: $(pgrep -f "capture.py full .*$DATA" | tr '\n' ' ')"; exit 1; fi
args=(); for e in $EXITS; do args+=(--exit "$e"); done
cd "$DATA"
pid=$(python3 -I "$HERE/run_detached.py" "$DATA/capture.log" caffeinate -is python3 -I "$HERE/capture.py" full \
      "$DATA/account-list/accounts.csv" "$DATA" "$CLI" "${args[@]}")
sleep 2
echo "started: caffeinate $pid, capture $(pgrep -f "capture.py full .*$DATA" | tr '\n' ' ')  progress: $DATA/progress.json"
