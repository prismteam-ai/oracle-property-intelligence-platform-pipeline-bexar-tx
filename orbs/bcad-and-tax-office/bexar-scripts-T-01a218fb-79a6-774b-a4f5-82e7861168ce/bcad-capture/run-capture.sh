#!/bin/bash
# Supervised BCAD capture (tag orb). Restarts after a crash; capture_http.py skips existing zips,
# so every restart resumes. batcher.py writes data/DONE and stops the run once nothing remains.
B=/home/user/bexar-bcad
cd "$B/bin" || exit 1
while [ ! -f "$B/data/DONE" ]; do
  echo "$(date -u +%FT%TZ) starting capture" >> "$B/data/supervisor.log"
  python3 -I capture_http.py full "$B/input/accounts.csv" "$B/data" --tag orb --mode light --parallel-years \
    --adaptive --workers 24 --adapt-cap 32 --adapt-floor 16 --adapt-step 8
  echo "$(date -u +%FT%TZ) capture exited rc=$?" >> "$B/data/supervisor.log"
  [ -f "$B/data/DONE" ] || sleep 30
done
echo "$(date -u +%FT%TZ) DONE, supervisor exiting" >> "$B/data/supervisor.log"
# stay up so the service supervisor does not restart a finished run
exec sleep infinity
