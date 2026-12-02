#!/bin/bash
# Permits part 3: BuildSA 2a + 8 SA legacy rule files, appended to the merged #196 group. Local only.
C4=~/bexar-data/converted4
if [ ! -f $C4/finalize5.exit ]; then
  ~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py \
    --out $C4/publish/pi-pr3 --published $C4/_work/publish/published-pi196 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main197.json \
    buildsa-permits=$C4/buildsa-permits/props sa-permits=$C4/sa-permits/props > $C4/finalize5.log 2>&1
  echo "exit $?" > $C4/finalize5.exit
fi
exec sleep infinity
