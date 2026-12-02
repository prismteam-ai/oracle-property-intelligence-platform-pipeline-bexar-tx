#!/bin/bash
# Part 7 dry run of the one-edit links: SA + BuildSA builds on the #236 base, then convert (validate on the live lexicon cache).
O=~/bexar-data/converted10; A=~/bexar-data/atlas/county7; T=~/code/oracle-bexar-convert/bexar-convert/tracks; PY=~/bexar-data/venv/bin/python3
export BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi236
export BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-p7 BEXAR_SEED_CID=bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu
cd /tmp
rm -rf $O/_work/sa-7 $O/_work/buildsa-7; mkdir -p $O/_work/sa-7 $O/_work/buildsa-7
BEXAR_SA_LINKS_FILE=$O/_work/links-part7-sa.jsonl $PY -I $T/sa-permits/build ~/bexar-data/sa-permits $O/_work/sa-7 > $O/_work/sa-7.out 2> $O/_work/sa-7.err; echo "sa build $?"
BEXAR_BUILDSA_LINKS_FILE=$O/_work/links-part7-buildsa.jsonl $PY -I $T/buildsa-permits/build ~/bexar-data/converted6/capture-bsa-all $O/_work/buildsa-7 > $O/_work/buildsa-7.out 2> $O/_work/buildsa-7.err; echo "buildsa build $?"
for t in sa buildsa; do tr=$([ $t = sa ] && echo sa-permits || echo buildsa-permits); rm -rf $O/dry/$tr
  BEXAR_CONVERT_OUT=$O/dry $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py $tr --prepared $O/_work/$t-7/prepared --workers 14 --batch 20 > $O/_work/dry-$t-7.log 2>&1; echo "convert $t $?"; tail -1 $O/_work/dry-$t-7.log; done
