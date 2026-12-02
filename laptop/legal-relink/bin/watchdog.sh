#!/bin/bash
# Restarts the SA legal relink pull if it dies; exits once all 12354 jobs are done.
B=~/bexar-data/legal-relink/legal-relink-resume
while true; do
  n=$(wc -l < $B/data/raw_full.jsonl | tr -d ' ')
  if [ "$n" -ge 7282 ]; then echo "$(date -u +%FT%TZ) watchdog done n=$n" >> ~/bexar-data/legal-relink/pull.log; exit 0; fi
  if ! pgrep -f scripts/pull.py >/dev/null; then
    echo "$(date -u +%FT%TZ) watchdog restart n=$n" >> ~/bexar-data/legal-relink/pull.log
    (cd $B && nohup caffeinate -i nice -n 10 ~/bexar-data/legal-relink/venv/bin/python scripts/pull.py --base-dir $B --workers 1 >> ~/bexar-data/legal-relink/pull.log 2>&1 </dev/null &)
  fi
  sleep 120
done
