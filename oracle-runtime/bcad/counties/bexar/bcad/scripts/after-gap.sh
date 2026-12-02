#!/bin/bash
# Wait until the gap run has finished (its lock is free and no gap process is left), then start the
# Chicago share run (share-chi) on the gap run's exit. Logs to $DATA/after-gap.log.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${DATA:-$HOME/bexar-data/bcad}"
while pgrep -f "capture_http\.py full .*--tag gap" >/dev/null; do sleep 20; done
echo "$(date -u +%FT%TZ) gap run finished; starting the Chicago share run" >> "$DATA/after-gap.log"
"$HERE/start-share.sh" chi chi=127.0.0.1:18082 >> "$DATA/after-gap.log" 2>&1
