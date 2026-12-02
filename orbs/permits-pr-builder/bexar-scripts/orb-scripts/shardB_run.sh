#!/bin/bash
# SA legal relink shard B supervisor (coordinator 2026-12-01/02):
#  - pull.py --workers 1 (its own pause, backoff and stop rules);
#  - restart after ~2 min when it self-stops on 3 consecutive failures;
#  - stop for good (TERMINAL) on block/challenge text, done, or an unexpected stop;
#  - SLOW-PAUSE (2026-12-02): rolling p50 of the last 20 lookups since the last (re)start > 17 s -> stop pull.py cleanly,
#    wait 30 min, let one lookup through; < 10 s -> resume (1 worker, same pacing); else wait 60, then 120 min, one
#    lookup after each wait. The third slow probe in a row is terminal. A good probe resets the backoff to 30 min;
#  - hang check: no new receipt for 5 min while pull.py runs -> kill its process group (Playwright driver + Chromium)
#    and restart it, logged as HANG. pull.py is not running during a SLOW-PAUSE, so the pause is never a hang;
#    a hang during a probe counts as a slow probe.
B=$HOME/bexar-in/shardB; PY=$HOME/bexar-data/pwenv/bin/python; L=$B/data/supervisor.log; R=$B/data/receipts_full.jsonl
HANG=${HANG:-300}; TICK=${TICK:-30}; SLOW=${SLOW:-17}; PROBE_OK=${PROBE_OK:-10}; WAITS=(${WAITS:-1800 3600 7200})
cd /tmp
# The orb service manager restarts an exited command: a terminal state (done/block/slow/unexpected) is final.
# TERMINAL is written only for those states, so stopping the service (e.g. for a restart) is not terminal.
if [ -f $B/data/TERMINAL ]; then cat $B/data/TERMINAL; exec sleep infinity; fi
log() { echo "$(date -u +%FT%TZ) $*" >> $L; }
term() { echo "exit $1 $(date -u +%FT%TZ)" > $B/data/TERMINAL; exit $1; }
nrec() { wc -l < $R 2>/dev/null || echo 0; }
stop_pull() { kill -TERM -- -$1 2>/dev/null; for _ in $(seq 10); do kill -0 $1 2>/dev/null || break; sleep 1; done; kill -KILL -- -$1 2>/dev/null; wait $1 2>/dev/null; }
# p50 of the last 20 receipts after line $1 (0 when fewer than 20)
p50_since() { $PY -I -c "
import json,statistics,sys
s=[json.loads(l)['secs'] for l in open('$R')][$1:][-20:]
print(statistics.median(s) if len(s)==20 else 0)"; }
secs_at() { sed -n "$1p" $R | $PY -I -c "import json,sys; print(json.loads(sys.stdin.read())['secs'])"; }
gt() { python3 -c "import sys; sys.exit(0 if float('$1')>float('$2') else 1)"; }
trap 'stop_pull $P; exit 143' TERM INT
log "supervisor start ($(nrec) receipts)"
k=-1   # backoff step: -1 = running normally; 0..2 = index into WAITS for the current pause
while true; do
  if [ $k -ge 0 ]; then
    log "SLOW-PAUSE waiting $(( WAITS[k] / 60 )) min (pause $((k + 1)) of ${#WAITS[@]})"; sleep ${WAITS[k]}
  fi
  base=$(nrec); probe=$(( k >= 0 ))
  # setsid: pull.py leads its own process group, so a stop also kills its browser.
  setsid $PY -I $B/scripts/pull.py --base-dir $B --workers 1 >> $B/data/pull.log 2>&1 &
  P=$!; started=$(date +%s)
  [ $probe -eq 1 ] && log "SLOW-PAUSE probe: one lookup ($base receipts)"
  while kill -0 $P 2>/dev/null; do
    if [ $probe -eq 1 ]; then sleep 2; else sleep $TICK; fi   # probe: decide after the first lookup
    n=$(nrec)
    if [ $probe -eq 1 ] && [ $n -gt $base ]; then
      s=$(secs_at $((base + 1)))
      if gt $PROBE_OK $s; then log "RESUME probe took $s s: resuming at 1 worker"; probe=0; k=-1
      else
        stop_pull $P; k=$((k + 1)); log "SLOW-PAUSE probe took $s s (>= $PROBE_OK s)"
        [ $k -ge ${#WAITS[@]} ] && { log "SLOW: ${#WAITS[@]} slow probes in a row: stopping for good"; term 4; }
        continue 2
      fi
    fi
    p=$(p50_since $base)
    if gt $p $SLOW; then
      stop_pull $P; k=0; log "SLOW-PAUSE p50 $p > $SLOW s since $(date -u -d @$started +%FT%TZ) ($n receipts)"; continue 2
    fi
    last=$(stat -c %Y $R 2>/dev/null || echo 0); [ $last -lt $started ] && last=$started
    if [ $(( $(date +%s) - last )) -ge $HANG ] && kill -0 $P 2>/dev/null; then
      stop_pull $P
      if [ $probe -eq 1 ]; then
        k=$((k + 1)); log "SLOW-PAUSE probe hung $HANG s"
        [ $k -ge ${#WAITS[@]} ] && { log "SLOW: ${#WAITS[@]} slow probes in a row: stopping for good"; term 4; }
      else log "HANG no new receipt since $(date -u -d @$last +%FT%TZ): restarting pull.py ($n receipts)"; fi
      continue 2
    fi
  done
  wait $P; rc=$?
  last=$(grep -E "DONE|STOPPED|STOP " $B/data/pull.log | tail -1)
  log "pull exit $rc: $last"
  [ $rc -eq 0 ] && { log "SHARD DONE"; term 0; }
  if echo "$last" | grep -q "block/challenge"; then log "BLOCK: not restarting"; term 3; fi
  if echo "$last" | grep -q "3 consecutive failures"; then sleep 120; continue; fi
  log "unexpected stop: not restarting"; term 5
done
