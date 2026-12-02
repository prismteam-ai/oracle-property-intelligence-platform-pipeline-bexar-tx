#!/bin/bash
C=~/bexar-data/converted6; A=~/bexar-data/atlas/county5
if [ ! -f $C/bsa5-build.exit ]; then
  rm -rf $C/_work/buildsa-5; mkdir -p $C/_work/buildsa-5
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi202 \
    ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build $C/capture-bsa5 $C/_work/buildsa-5 > $C/_work/buildsa-5.out 2> $C/_work/buildsa-5.err
  echo "buildsa $?" > $C/bsa5-build.exit
fi
exec sleep infinity
