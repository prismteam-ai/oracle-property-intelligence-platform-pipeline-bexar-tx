#!/bin/bash
# Part 7 dry run with the BxCoMAT v2 links: SA + BuildSA (one-edit + bx [+ COSA item 2]) and staged sources (staged-sources-7bx.json)
# on the #236 base, then convert (validate on the live-lexicon cache).
O=~/bexar-data/converted10; A=~/bexar-data/atlas/county7; T=~/code/oracle-bexar-convert/bexar-convert/tracks; PY=~/bexar-data/venv/bin/python3
export BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi236
export BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-p7 BEXAR_SEED_CID=bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu
cd /tmp
rm -rf $O/_work/sa-7bx $O/_work/buildsa-7bx $O/_work/staged-7bx; mkdir -p $O/_work/sa-7bx $O/_work/buildsa-7bx $O/_work/staged-7bx
BEXAR_SA_LINKS_FILE=$O/_work/bx7/links-part7-sa-all.jsonl $PY -I $T/sa-permits/build ~/bexar-data/sa-permits $O/_work/sa-7bx > $O/_work/sa-7bx.out 2> $O/_work/sa-7bx.err; echo "sa build $?"
BEXAR_BUILDSA_LINKS_FILE=$O/_work/bx7/links-part7-buildsa-all.jsonl $PY -I $T/buildsa-permits/build ~/bexar-data/converted6/capture-bsa-all $O/_work/buildsa-7bx > $O/_work/buildsa-7bx.out 2> $O/_work/buildsa-7bx.err; echo "buildsa build $?"
$PY -I $T/staged-sources/build $O/_work/staged-sources-7bx.json $O/_work/staged-7bx > $O/_work/staged-7bx.out 2> $O/_work/staged-7bx.err; echo "staged build $?"
for t in sa buildsa staged; do tr=$([ $t = sa ] && echo sa-permits || ([ $t = buildsa ] && echo buildsa-permits || echo staged-sources)); rm -rf $O/dry7bx/$tr
  BEXAR_CONVERT_OUT=$O/dry7bx $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py $tr --prepared $O/_work/$t-7bx/prepared --workers 14 --batch 20 > $O/_work/dry7bx-$t.log 2>&1; echo "convert $t $?"; tail -1 $O/_work/dry7bx-$t.log; done
