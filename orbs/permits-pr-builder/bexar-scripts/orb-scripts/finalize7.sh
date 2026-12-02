#!/bin/bash
# Permits part 5: sa-permits (link file) + buildsa-permits + staged-sources, appended to the #202 group. Local only.
C=~/bexar-data/converted6; P=~/code/oracle-bexar-convert/bexar-convert/publish
export ELEPHANT_SCHEMA_CACHE_DIR=$(~/bexar-data/venv/bin/python -I -c "import sys;sys.path.insert(0,'/home/user/code/oracle-bexar-convert/bexar-convert/runner');import convert as C;print(C.PINNED_CACHE)")
if [ ! -f $C/finalize7.exit ]; then
  mkdir -p $C/_work/publish
  [ -f $C/_work/publish/published-pi202/SOURCE.json ] || ~/bexar-data/venv/bin/python -I $P/published_from_group.py ~/bexar-data/converted5/publish/pi-pr4/group $C/_work/publish/published-pi202 > $C/pfg.log 2>&1
  echo "pfg $?" > $C/finalize7.status
  ~/bexar-data/venv/bin/python -I $P/finalize_pi.py --out $C/publish/pi-pr5 --published $C/_work/publish/published-pi202 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main202.json \
    sa-permits=$C/sa-permits/props buildsa-permits=$C/buildsa-permits/props staged-sources=$C/staged-sources/props > $C/finalize7.log 2>&1
  echo "finalize $?" >> $C/finalize7.status
  echo done > $C/finalize7.exit
fi
exec sleep infinity
