#!/bin/bash
# Re-run the refactored sa-permits build on #188's inputs into a scratch dir (equivalence check).
export BEXAR_SITUS_TSV=/home/user/bexar-in/permits2/x/bexar-data/converted/_work/sa-permits/situs.tsv
W=/home/user/bexar-data/scratch/sa-recheck; rm -rf $W; mkdir -p $W
nice -n 10 ~/bexar-data/venv/bin/python3 -I ~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/build ~/bexar-data/sa-permits $W > $W.out 2> $W.err
echo "exit $?" >> $W.out
exec sleep infinity
