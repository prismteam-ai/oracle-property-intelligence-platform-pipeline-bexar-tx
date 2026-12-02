#!/bin/bash
# Permits part 3 inputs against the #190 County group, deduped against the #196 PI group.
C4=~/bexar-data/converted4; A=~/bexar-data/atlas/county4
if [ ! -f $C4/part3-build.exit ]; then
  rm -rf $C4/_work/buildsa-2a $C4/_work/sa-part3
  mkdir -p $C4/_work/buildsa-2a $C4/_work/sa-part3
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi196 \
    ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build ~/bexar-in/permits3b/x $C4/_work/buildsa-2a > $C4/_work/buildsa-2a.out 2> $C4/_work/buildsa-2a.err
  echo "buildsa $?" > $C4/part3-build.status
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_SA_LINKS_FILE=$C4/_work/links-part3.jsonl \
    nice -n 10 ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/build ~/bexar-data/sa-permits $C4/_work/sa-part3 > $C4/_work/sa-part3.out 2> $C4/_work/sa-part3.err
  echo "sa $?" >> $C4/part3-build.status
  echo done > $C4/part3-build.exit
fi
exec sleep infinity
