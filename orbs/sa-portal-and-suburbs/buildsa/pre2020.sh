#!/bin/bash
# BuildSA Building before 2020-11, newest year first, down to 1998. Laptop pacing; stops on any refusal. Idempotent.
export HS=/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell
O=/home/user/workspace/buildsa/pre2020; mkdir -p $O; cd "$(dirname "$0")"
if [ -f $O/STOPPED ] || [ -f $O/ALLDONE ]; then exec sleep infinity; fi
for y in $(seq 2020 -1 1998); do
  [ -f $O/year-$y.done ] && continue
  to=$y-12; [ $y = 2020 ] && to=2020-10
  node aca-run.mjs --out $O --modules Building --from $y-01 --to $to --unit month --workers 1 --gap-ms 60000 --slow-s 45 --cool-ms 300000 >> $O/runner.out 2>&1
  last=$(tail -1 $O/runner.out)
  if echo "$last" | grep -q '"stopped_on_refusal":true'; then echo "REFUSAL $y $(date -u +%FT%TZ)" > $O/STOPPED; exec sleep infinity; fi
  if echo "$last" | grep -q '"remaining":0'; then echo "$last" > $O/year-$y.done; else echo "INCOMPLETE $y $last" > $O/STOPPED; exec sleep infinity; fi
done
date -u +%FT%TZ > $O/ALLDONE; exec sleep infinity
