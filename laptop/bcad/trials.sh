#!/bin/bash
# Three ~10-minute trials on the real run (captures count toward the full run).
S=~/code/oracle-bexar-bcad/skills/use-oracle/runtime/counties/bexar/bcad/scripts/capture.py
D=~/bexar-data/bcad; A=$D/account-list/accounts.csv; CLI=~/bexar-data/bin/elephant-cli
P="--exit mkc=http://127.0.0.1:18081:8 --exit chi=http://127.0.0.1:18082:8 --exit txc=http://127.0.0.1:18083:8"
run(){ name=$1; shift; echo "$name start $(date +%s)" >> $D/trials.log
  caffeinate -is python3 -I $S full $A $D $CLI --duration 600 "$@" >> $D/capture.log 2>&1
  echo "$name end $(date +%s)" >> $D/trials.log; cp $D/progress.json $D/trial-$name-progress.json; }
cd $D
run A2-direct32 --exit direct=direct:32
run C2-direct24+3x8 --exit direct=direct:24 $P
run B2-direct32+3x8 --exit direct=direct:32 $P
echo ALLDONE >> $D/trials.log
