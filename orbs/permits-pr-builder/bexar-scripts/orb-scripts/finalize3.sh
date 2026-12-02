#!/bin/bash
# Pending Bexar PI build (BuildSA part 1 + 17 SmartGov) on top of the merged #188 group. Local only.
C3=~/bexar-data/converted3
if [ ! -f $C3/finalize.exit ]; then
  ~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py \
    --out $C3/publish/property_improvement --published $C3/_work/publish/published-pi188 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main.json \
    buildsa-permits=$C3/buildsa-permits/props city-permits=$C3/city-permits/props > $C3/publish-finalize.log 2>&1
  echo "exit $?" > $C3/finalize.exit
fi
exec sleep infinity
