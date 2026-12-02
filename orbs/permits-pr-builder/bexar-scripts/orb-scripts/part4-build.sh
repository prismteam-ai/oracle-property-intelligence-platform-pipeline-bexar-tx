#!/bin/bash
# Permits part 4, existing tracks with link files, against the #197 County group, deduped against #199.
C5=~/bexar-data/converted5; A=~/bexar-data/atlas/county5
if [ ! -f $C5/part4-build.exit ]; then
  rm -rf $C5/_work/buildsa-4 $C5/_work/sa-4; mkdir -p $C5/_work/buildsa-4 $C5/_work/sa-4
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi199 BEXAR_BUILDSA_LINKS_FILE=$C5/_work/links-part4-buildsa.jsonl \
    ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build ~/bexar-in/permits3b/x $C5/_work/buildsa-4 > $C5/_work/buildsa-4.out 2> $C5/_work/buildsa-4.err
  echo "buildsa $?" > $C5/part4-build.status
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_SA_LINKS_FILE=$C5/_work/links-part4-sa.jsonl \
    nice -n 10 ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/build ~/bexar-data/sa-permits $C5/_work/sa-4 > $C5/_work/sa-4.out 2> $C5/_work/sa-4.err
  echo "sa $?" >> $C5/part4-build.status
  echo done > $C5/part4-build.exit
fi
exec sleep infinity
