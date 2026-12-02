#!/bin/bash
# sa-permits build, rule (c) links only, against the current County group; dedupe against the pending group.
W=~/bexar-data/converted3/_work/sa-rulec
if [ ! -f $W.exit ]; then
  mkdir -p $W
  BEXAR_ATLAS_DIR=~/bexar-data/atlas/county2-pending BEXAR_SEEDS=~/bexar-data/atlas/county2/published-seeds.jsonl \
  BEXAR_SITUS_TSV=~/bexar-data/atlas/county2/situs.tsv BEXAR_SA_LINKS_FILE=~/bexar-in/sa-legacy-c/links-c-nozip.jsonl.gz \
    nice -n 10 ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/build ~/bexar-data/sa-permits $W > $W.out 2> $W.err
  echo "exit $?" > $W.exit
fi
exec sleep infinity
