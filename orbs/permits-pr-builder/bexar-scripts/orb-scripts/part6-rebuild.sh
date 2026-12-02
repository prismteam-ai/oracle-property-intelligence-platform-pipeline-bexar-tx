#!/bin/bash
# Part 6 rebuild: re-run the given builds (sa / buildsa / staged), reconvert those tracks from scratch, finalize. Local only.
# usage: part6-rebuild.sh <tag> <track...>   (writes ~/bexar-data/converted7/rebuild-<tag>.exit)
C=~/bexar-data/converted7; A=~/bexar-data/atlas/county7; T=~/code/oracle-bexar-convert/bexar-convert/tracks; PY=~/bexar-data/venv/bin/python3
TAG=$1; shift
export BEXAR_ATLAS_DIR=$A BEXAR_SEEDS=$A/published-seeds.jsonl BEXAR_SITUS_TSV=$A/situs.tsv BEXAR_PUBLISHED_PI_DIR=~/bexar-data/atlas/pi214
if [ ! -f $C/rebuild-$TAG.exit ]; then
  s=$(date +%s); : > $C/rebuild-$TAG.status
  for t in "$@"; do
    case $t in
      sa) d=sa-6; tr=sa-permits; rm -rf $C/_work/$d; mkdir -p $C/_work/$d
          BEXAR_SA_LINKS_FILE=$C/_work/links-part6-sa.jsonl $PY -I $T/sa-permits/build ~/bexar-data/sa-permits $C/_work/$d > $C/_work/$d.out 2> $C/_work/$d.err ;;
      buildsa) d=buildsa-6; tr=buildsa-permits; rm -rf $C/_work/$d; mkdir -p $C/_work/$d
          BEXAR_BUILDSA_LINKS_FILE=$C/_work/links-part6-buildsa.jsonl $PY -I $T/buildsa-permits/build ~/bexar-data/converted6/capture-bsa-all $C/_work/$d > $C/_work/$d.out 2> $C/_work/$d.err ;;
      staged) d=staged-6; tr=staged-sources; rm -rf $C/_work/$d; mkdir -p $C/_work/$d
          $PY -I $T/staged-sources/build $C/_work/staged-sources-6.json $C/_work/$d > $C/_work/$d.out 2> $C/_work/$d.err ;;
    esac
    echo "build $t $?" >> $C/rebuild-$TAG.status
    rm -rf $C/$tr
    (cd /tmp && BEXAR_CONVERT_OUT=$C BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-latest BEXAR_SEED_CID=bafkreie6gaath3j4a74vq3hrdmsye52lx5tcbgb4tebzggiu7pmpbabpoa \
      $PY -I /home/user/workspace/.amp/in/orb-backup/drive.py $tr --prepared $C/_work/$d/prepared --workers 14 --batch 50 > $C/convert-$tr.log 2>&1)
    echo "convert $t $?" >> $C/rebuild-$TAG.status
  done
  rm -f $C/finalize8.exit
  BEXAR_SCHEMA_CACHE=$HOME/bexar-data/converted/_work/schema-cache-latest $PY -I ~/code/oracle-bexar-convert/bexar-convert/publish/finalize_pi.py \
    --out $C/publish/pi-pr6 --published $C/_work/publish/published-pi214 --atlas-page-from /home/user/workspace/.amp/in/orb-backup/bexar-main-p6.json \
    staged-sources=$C/staged-sources/props sa-permits=$C/sa-permits/props buildsa-permits=$C/buildsa-permits/props > $C/finalize-$TAG.log 2>&1
  echo "finalize $?" >> $C/rebuild-$TAG.status
  echo "seconds $(( $(date +%s)-s ))" > $C/rebuild-$TAG.exit
fi
exec sleep infinity
