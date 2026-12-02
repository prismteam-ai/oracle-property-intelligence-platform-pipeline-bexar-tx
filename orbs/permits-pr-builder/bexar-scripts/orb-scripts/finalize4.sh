#!/bin/bash
# PR build: BuildSA part 1 + 17 SmartGov + SA legacy rule (c), on the merged #188 group, minus the 3,086 retired-account properties.
C3=~/bexar-data/converted3
if [ ! -f $C3/finalize4.exit ]; then
  ~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py \
    --out $C3/publish/pi-pr --published $C3/_work/publish/published-pi188 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main.json \
    --drop-published $C3/_work/drop-published.txt \
    buildsa-permits=$C3/buildsa-permits/props city-permits=$C3/city-permits/props sa-permits=$C3/sa-permits/props > $C3/finalize4.log 2>&1
  echo "exit $?" > $C3/finalize4.exit
fi
exec sleep infinity
