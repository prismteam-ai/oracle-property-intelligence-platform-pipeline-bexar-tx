#!/bin/bash
# usage: worker.sh TAG YEARS...  -- loops until all listed years' downloaded pages are processed and downloads finished
cd "$(dirname "$0")"; export UNT_TAG=$1 OMP_THREAD_LIMIT=1; shift
while true; do
  python3 run_pages.py "$@" >> /tmp/worker_$UNT_TAG.log 2>&1
  grep -q '^done' /tmp/dl_pages.log && { python3 run_pages.py "$@" >> /tmp/worker_$UNT_TAG.log 2>&1; echo finished >> /tmp/worker_$UNT_TAG.log; sleep infinity; }
  sleep 60
done
