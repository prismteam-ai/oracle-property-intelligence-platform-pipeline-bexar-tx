#!/bin/bash
# Permits part 5: SA legacy link file (relink+token+geo) and BuildSA (current+hole+pre-2020) against #202.
C=~/bexar-data/converted6; A=~/bexar-data/atlas/county6
if [ ! -f $C/part5-build.exit ]; then
  rm -rf $C/_work/buildsa-p5 $C/_work/sa-p5; mkdir -p $C/_work/buildsa-p5 $C/_work/sa-p5
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi202 \
    ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/buildsa-permits/build $C/capture-bsa-all $C/_work/buildsa-p5 > $C/_work/buildsa-p5.out 2> $C/_work/buildsa-p5.err
  echo "buildsa $?" > $C/part5-build.status
  BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_SA_LINKS_FILE=$C/_work/links-part5-sa.jsonl \
    ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/build ~/bexar-data/sa-permits $C/_work/sa-p5 > $C/_work/sa-p5.out 2> $C/_work/sa-p5.err
  echo "sa $?" >> $C/part5-build.status
  echo done > $C/part5-build.exit
fi
exec sleep infinity
