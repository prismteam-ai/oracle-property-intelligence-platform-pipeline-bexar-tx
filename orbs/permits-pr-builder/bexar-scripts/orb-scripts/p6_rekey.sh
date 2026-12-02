#!/bin/bash
# Part 6: re-key the #214 group (pi-pr5/group) to the latest lexicon keys; proof root must equal the live #214 entry.
C=~/bexar-data/converted7; P=~/code/oracle-bexar-convert/bexar-convert/publish
if [ ! -f $C/rekey.exit ]; then
  s=$(date +%s)
  BEXAR_SCHEMA_CACHE=~/bexar-data/converted/_work/schema-cache-latest ~/bexar-data/venv/bin/python -I $P/published_from_group.py \
    --rekey-from ~/bexar-data/converted/_work/schema-cache-pinned ~/bexar-data/converted6/publish/pi-pr5/group $C/_work/publish/published-pi214 > $C/rekey.log 2>&1
  echo "exit $? seconds $(( $(date +%s) - s ))" > $C/rekey.exit
fi
exec sleep infinity
