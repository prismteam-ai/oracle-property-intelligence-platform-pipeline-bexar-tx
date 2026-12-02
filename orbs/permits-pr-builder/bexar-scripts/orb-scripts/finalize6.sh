#!/bin/bash
# Permits part 4: BuildSA rule links + staged-sources, appended to the merged #199 group. Local only.
C5=~/bexar-data/converted5; P=~/code/oracle-bexar-convert/bexar-convert/publish
export ELEPHANT_SCHEMA_CACHE_DIR=$(~/bexar-data/venv/bin/python -I -c "import sys;sys.path.insert(0,'/home/user/code/oracle-bexar-convert/bexar-convert/runner');import convert as C;print(C.PINNED_CACHE)")
if [ ! -f $C5/finalize6.exit ]; then
  mkdir -p $C5/_work/publish
  [ -f $C5/_work/publish/published-pi199/SOURCE.json ] || ~/bexar-data/venv/bin/python -I $P/published_from_group.py ~/bexar-data/converted4/publish/pi-pr3/group $C5/_work/publish/published-pi199 > $C5/pfg.log 2>&1
  echo "pfg $?" > $C5/finalize6.status
  ~/bexar-data/venv/bin/python -I $P/finalize_pi.py --out $C5/publish/pi-pr4 --published $C5/_work/publish/published-pi199 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main199.json \
    buildsa-permits=$C5/buildsa-permits/props staged-sources=$C5/staged-sources/props > $C5/finalize6.log 2>&1
  echo "finalize $?" >> $C5/finalize6.status
  echo done > $C5/finalize6.exit
fi
exec sleep infinity
