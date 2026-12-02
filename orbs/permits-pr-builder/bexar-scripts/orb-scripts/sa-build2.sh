#!/bin/bash
# usage: sa-build2.sh <mode> <work-dir>  (patched sa-permits build against the shipped situs.tsv)
export BEXAR_SA_MATCH=$1 BEXAR_SITUS_TSV=~/bexar-in/permits2/x/bexar-data/converted/_work/sa-permits/situs.tsv
mkdir -p $2
~/bexar-data/venv/bin/python -I ~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/build ~/bexar-data/sa-permits $2 > $2/build.out 2> $2/build.err
echo "exit $?" >> $2/build.out
exec sleep infinity
