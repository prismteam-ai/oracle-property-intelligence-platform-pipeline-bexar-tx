#!/bin/bash
# Supervised: probe every candidate (resumable), then capture the Real/Mobile Home 2026 hits.
# A refusal (403/429/challenge) writes STOPPED and nothing restarts; success writes DONE.
O=/home/user/workspace/bcad-missing
M=/home/user/bexar-bcad/missing
log() { echo "$(date -u +%FT%TZ) $*" >> "$O/run.log"; }
while [ ! -f "$O/DONE" ] && [ ! -f "$O/STOPPED" ]; do
  log "probe start"
  python3 -I "$M/probe_missing.py" "$O/candidates.txt" "$O/probe-results.jsonl" 24 --no-2027 >> "$O/run.log" 2>&1
  rc=$?
  if [ $rc = 3 ]; then log "probe refused: STOPPED"; date -u +%FT%TZ > "$O/STOPPED"; break; fi
  if [ $rc != 0 ]; then log "probe exited rc=$rc, retry in 60 s"; sleep 60; continue; fi
  log "probe complete; capturing hits"
  python3 -I "$M/capture_hits.py" >> "$O/run.log" 2>&1
  rc=$?
  if [ $rc = 3 ]; then log "capture saw 403/429: STOPPED"; date -u +%FT%TZ > "$O/STOPPED"; break; fi
  if [ $rc = 0 ]; then log "DONE"; date -u +%FT%TZ > "$O/DONE"; break; fi
  log "capture exited rc=$rc, retry in 60 s"; sleep 60
done
exec sleep infinity
