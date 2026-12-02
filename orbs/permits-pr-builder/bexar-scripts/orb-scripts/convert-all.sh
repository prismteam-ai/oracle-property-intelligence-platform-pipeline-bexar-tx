#!/bin/bash
# sa-permits then city-permits, 24 workers, batch 50; logs to ~/bexar-data/converted/drive-<track>.log
PY=~/bexar-data/venv/bin/python
for t in sa-permits city-permits; do
  $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py $t --workers 24 --batch 50 > ~/bexar-data/converted/drive-$t.log 2>&1 || { echo "$t exit $?"; exit 1; }
done
echo ALL_DONE > ~/bexar-data/converted/drive.done
