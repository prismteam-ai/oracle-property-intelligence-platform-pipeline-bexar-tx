#!/bin/bash
# Permits part 6: append to the re-keyed #214 group, latest lexicon. Local only.
C=~/bexar-data/converted7; P=~/code/oracle-bexar-convert/bexar-convert/publish
export BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-latest
if [ ! -f $C/finalize8.exit ]; then
  s=$(date +%s)
  ~/bexar-data/venv/bin/python -I $P/finalize_pi.py --out $C/publish/pi-pr6 --published $C/_work/publish/published-pi214 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main-p6.json \
    staged-sources=$C/staged-sources/props sa-permits=$C/sa-permits/props buildsa-permits=$C/buildsa-permits/props > $C/finalize8.log 2>&1
  echo "finalize $? seconds $(( $(date +%s)-s ))" > $C/finalize8.exit
fi
exec sleep infinity
