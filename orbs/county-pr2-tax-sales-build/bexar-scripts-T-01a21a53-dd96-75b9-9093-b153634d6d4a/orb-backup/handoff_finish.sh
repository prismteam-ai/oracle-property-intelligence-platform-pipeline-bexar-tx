#!/bin/bash
# wait for merge_tables (pid 2104291) to exit, then retire the paused v1 finish script and start finish_pr2b.py (v2)
D=/home/user/bexar-data/converted/_work/publish/county/pr2b
test -e /home/user/pr2b/handoff.done && exec sleep infinity
while kill -0 2104291 2>/dev/null; do sleep 10; done
kill -KILL 2101216 2>/dev/null
if [ -s $D/tables-merged/tables.car ]; then
  amp orb service stop pr2b-finish >/dev/null 2>&1
  amp orb service start pr2b-finish2 --command 'python3 -I /home/user/workspace/.amp/in/orb-backup/finish_pr2b.py > /home/user/pr2b/finish2.out 2>&1; sleep infinity' >/dev/null 2>&1
  echo started > /home/user/pr2b/handoff.done
else
  echo "merge ended without tables.car" > /home/user/pr2b/handoff.done
fi
exec sleep infinity
