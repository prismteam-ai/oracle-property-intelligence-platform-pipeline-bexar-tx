#!/bin/bash
# Part 6 on the #214 lexicon (live manifest since ~13:28Z = pinned 7084b933 + loan-only changes): published base = #214 group
# as is, the same prepared zips as converted7, converted on the pinned cache. Local only.
O=~/bexar-data/converted7old; C=~/bexar-data/converted7; P=~/code/oracle-bexar-convert/bexar-convert/publish; PY=~/bexar-data/venv/bin/python3
export BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-pinned BEXAR_SEED_CID=bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu
mkdir -p $O/_work/publish
if [ ! -f $O/oldkeys.exit ]; then
  s=$(date +%s); : > $O/oldkeys.status
  [ -f $O/_work/publish/published-pi214/SOURCE.json ] || $PY -I $P/published_from_group.py ~/bexar-data/converted6/publish/pi-pr5/group $O/_work/publish/published-pi214 > $O/pfg.log 2>&1
  echo "pfg $?" >> $O/oldkeys.status
  for t in staged-sources:staged-6 sa-permits:sa-6 buildsa-permits:buildsa-6; do
    rm -rf $O/${t%%:*}
    (cd /tmp && BEXAR_CONVERT_OUT=$O $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py ${t%%:*} --prepared $C/_work/${t##*:}/prepared --workers 14 --batch 50 > $O/convert-${t%%:*}.log 2>&1)
    echo "convert ${t%%:*} $?" >> $O/oldkeys.status
  done
  $PY -I $P/finalize_pi.py --out $O/publish/pi-pr6 --published $O/_work/publish/published-pi214 \
    --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main-p6.json \
    staged-sources=$O/staged-sources/props sa-permits=$O/sa-permits/props buildsa-permits=$O/buildsa-permits/props > $O/finalize.log 2>&1
  echo "finalize $?" >> $O/oldkeys.status
  echo "seconds $(( $(date +%s)-s ))" > $O/oldkeys.exit
fi
exec sleep infinity
