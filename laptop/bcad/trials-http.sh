#!/bin/bash
S=~/code/oracle-bexar-bcad/skills/use-oracle/runtime/counties/bexar/bcad/scripts/capture_http.py
D=~/bexar-data/bcad; A=$D/account-list/accounts.csv
run(){ name=$1; dur=$2; shift 2; echo "$name start $(date +%s)" >> $D/trials-http.log
  caffeinate -is python3 -I $S full $A $D --duration $dur "$@" >> $D/capture.log 2>&1
  echo "$name end $(date +%s)" >> $D/trials-http.log; cp $D/progress.json $D/trial-http-$name.json; }
cd $D
for t in "$@"; do n=${t%%:*}; rest=${t#*:}; w=${rest%%:*}; dur=${rest#*:}; run $n $dur --workers $w ${EXTRA:-}; done
echo ALLDONE >> $D/trials-http.log
