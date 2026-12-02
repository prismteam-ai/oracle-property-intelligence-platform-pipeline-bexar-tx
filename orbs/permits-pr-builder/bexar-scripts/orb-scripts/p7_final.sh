#!/bin/bash
# Part 7 FINAL on the live lexicon 6e5202cf (Seed bafkreidrj3…, PI bafkreicyzlp…): SA + BuildSA + staged sources (as staged in
# converted10/_work, published-moves read from the re-keyed #236 group), convert, finalize on the re-keyed #236 base with the 56 drops.
O=~/bexar-data/converted11; W10=~/bexar-data/converted10/_work; A=~/bexar-data/atlas/county7; T=~/code/oracle-bexar-convert/bexar-convert/tracks; PY=~/bexar-data/venv/bin/python3
PUB=$W10/publish/published-pi236; S=$O/final.status
export BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi236
export BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-6e5202cf BEXAR_SEED_CID=bafkreidrj3bayv35p4fyn6ccazncqdngomt76dvvq3m3r37j7qz3qmtqpq
mkdir -p $O/_work; cd /tmp; : > $S; s=$(date +%s)
jq --arg g "$PUB/props" --arg i "$PUB/index.jsonl" '."published-moves".group=$g | ."published-moves".index=$i' $W10/staged-sources-7bx.json > $O/_work/staged-sources-7final.json
for t in sa buildsa staged; do
  case $t in
    sa) tr=sa-permits; rm -rf $O/_work/sa-7; mkdir -p $O/_work/sa-7
        BEXAR_SA_LINKS_FILE=$W10/bx7/links-part7-sa-all.jsonl $PY -I $T/sa-permits/build ~/bexar-data/sa-permits $O/_work/sa-7 > $O/_work/sa-7.out 2> $O/_work/sa-7.err ;;
    buildsa) tr=buildsa-permits; rm -rf $O/_work/buildsa-7; mkdir -p $O/_work/buildsa-7
        BEXAR_BUILDSA_LINKS_FILE=$W10/bx7/links-part7-buildsa-all.jsonl $PY -I $T/buildsa-permits/build ~/bexar-data/converted6/capture-bsa-all $O/_work/buildsa-7 > $O/_work/buildsa-7.out 2> $O/_work/buildsa-7.err ;;
    staged) tr=staged-sources; rm -rf $O/_work/staged-7; mkdir -p $O/_work/staged-7
        $PY -I $T/staged-sources/build $O/_work/staged-sources-7final.json $O/_work/staged-7 > $O/_work/staged-7.out 2> $O/_work/staged-7.err ;;
  esac
  echo "build $t $?" >> $S
  rm -rf $O/$tr
  BEXAR_CONVERT_OUT=$O $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py $tr --prepared $O/_work/$t-7/prepared --workers 14 --batch 20 > $O/convert-$tr.log 2>&1
  echo "convert $t $? $(tail -1 $O/convert-$tr.log)" >> $S
done
$PY -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py --out $O/publish/pi-pr7 --published $PUB \
  --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-236.json \
  --drop-published-permits ~/bexar-in/next/xmethod/drop-published-permits.tsv \
  staged-sources=$O/staged-sources/props sa-permits=$O/sa-permits/props buildsa-permits=$O/buildsa-permits/props > $O/finalize.log 2>&1
echo "finalize $?" >> $S
echo "seconds $(( $(date +%s)-s ))" > $O/final.exit
