#!/bin/bash
# Part 6 clean rebuild on #214's lexicon keys (pinned cache = live manifest 5d8f7315…): countywide situs_suffix_omitted_unique
# links + Olmos Park MGO. Base = #214 group as is (converted7old/_work/publish/published-pi214). Local only.
# usage: part6-final.sh <tag>   (writes ~/bexar-data/converted8/final-<tag>.exit)
O=${P6_OUT:-~/bexar-data/converted8}; A=~/bexar-data/atlas/county7; T=~/code/oracle-bexar-convert/bexar-convert/tracks; PY=~/bexar-data/venv/bin/python3
TAG=$1
export BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi214
export BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-pinned BEXAR_SEED_CID=bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu
if [ ! -f $O/final-$TAG.exit ]; then
  s=$(date +%s); : > $O/final-$TAG.status
  for t in sa buildsa staged; do
    case $t in
      sa) d=sa-6; tr=sa-permits; rm -rf $O/_work/$d; mkdir -p $O/_work/$d
          BEXAR_SA_LINKS_FILE=$O/_work/links-part6-sa.jsonl $PY -I $T/sa-permits/build ~/bexar-data/sa-permits $O/_work/$d > $O/_work/$d.out 2> $O/_work/$d.err ;;
      buildsa) d=buildsa-6; tr=buildsa-permits; rm -rf $O/_work/$d; mkdir -p $O/_work/$d
          BEXAR_BUILDSA_LINKS_FILE=$O/_work/links-part6-buildsa.jsonl $PY -I $T/buildsa-permits/build ~/bexar-data/converted6/capture-bsa-all $O/_work/$d > $O/_work/$d.out 2> $O/_work/$d.err ;;
      staged) d=staged-6; tr=staged-sources; rm -rf $O/_work/$d; mkdir -p $O/_work/$d
          $PY -I $T/staged-sources/build $O/_work/staged-sources-6.json $O/_work/$d > $O/_work/$d.out 2> $O/_work/$d.err ;;
    esac
    echo "build $t $?" >> $O/final-$TAG.status
    rm -rf $O/$tr
    (cd /tmp && BEXAR_CONVERT_OUT=$O $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py $tr --prepared $O/_work/$d/prepared --workers 14 --batch 50 > $O/convert-$tr.log 2>&1)
    echo "convert $t $?" >> $O/final-$TAG.status
  done
  $PY -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py --out $O/publish/pi-pr6 \
    --published ~/bexar-data/converted7old/_work/publish/published-pi214 --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main-p6.json \
    staged-sources=$O/staged-sources/props sa-permits=$O/sa-permits/props buildsa-permits=$O/buildsa-permits/props > $O/finalize-$TAG.log 2>&1
  echo "finalize $?" >> $O/final-$TAG.status
  echo "seconds $(( $(date +%s)-s ))" > $O/final-$TAG.exit
fi
exec sleep infinity
