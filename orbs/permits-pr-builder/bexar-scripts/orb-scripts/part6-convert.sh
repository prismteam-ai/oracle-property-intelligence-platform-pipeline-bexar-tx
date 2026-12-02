#!/bin/bash
# Permits part 6: convert the three prepared sets on the latest lexicon (Seed bafkreie6gaath3..., PI bafkreiajy3...).
O=~/bexar-data/converted7; D=/home/user/workspace/.amp/in/orb-backup/drive.py
export BEXAR_CONVERT_OUT=$O BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-latest BEXAR_SEED_CID=bafkreie6gaath3j4a74vq3hrdmsye52lx5tcbgb4tebzggiu7pmpbabpoa
if [ ! -f $O/p6-convert.exit ]; then
  cd /tmp; s=$(date +%s)
  for t in staged-sources:staged-6 sa-permits:sa-6 buildsa-permits:buildsa-6; do
    ~/bexar-data/venv/bin/python -I $D ${t%%:*} --prepared $O/_work/${t##*:}/prepared --workers 14 --batch 50 > $O/convert-${t%%:*}.log 2>&1
    echo "${t%%:*} $?" >> $O/p6-convert.status
  done
  echo "seconds $(( $(date +%s)-s ))" > $O/p6-convert.exit
fi
exec sleep infinity
