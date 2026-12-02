#!/bin/bash
# Permits part 6: staged-sources (MGO, BH, CG, FM, LV21-24, BSB, OSSF, unit relinks) + SA legacy and BuildSA link files, against #214.
C=~/bexar-data/converted7; A=~/bexar-data/atlas/county7; T=~/code/oracle-bexar-convert/bexar-convert/tracks; PY=~/bexar-data/venv/bin/python3
export BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi214
if [ ! -f $C/part6-build.exit ]; then
  rm -rf $C/_work/staged-6 $C/_work/sa-6 $C/_work/buildsa-6; mkdir -p $C/_work/staged-6 $C/_work/sa-6 $C/_work/buildsa-6
  s=$(date +%s); $PY -I $T/staged-sources/build $C/_work/staged-sources-6.json $C/_work/staged-6 > $C/_work/staged-6.out 2> $C/_work/staged-6.err
  echo "staged $? $(( $(date +%s)-s ))s" > $C/part6-build.status
  s=$(date +%s); BEXAR_SA_LINKS_FILE=$C/_work/links-part6-sa.jsonl $PY -I $T/sa-permits/build ~/bexar-data/sa-permits $C/_work/sa-6 > $C/_work/sa-6.out 2> $C/_work/sa-6.err
  echo "sa $? $(( $(date +%s)-s ))s" >> $C/part6-build.status
  s=$(date +%s); BEXAR_BUILDSA_LINKS_FILE=$C/_work/links-part6-buildsa.jsonl $PY -I $T/buildsa-permits/build ~/bexar-data/converted6/capture-bsa-all $C/_work/buildsa-6 > $C/_work/buildsa-6.out 2> $C/_work/buildsa-6.err
  echo "buildsa $? $(( $(date +%s)-s ))s" >> $C/part6-build.status
  echo done > $C/part6-build.exit
fi
exec sleep infinity
