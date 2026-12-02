#!/bin/bash
cd /home/user/workspace/.amp/in/orb-backup
while IFS=$'\t' read pid sn pd st yb addr; do
  [ "$pd" = "-" ] && pd=""
  echo "### $pid yb=$yb $addr  [sn=$sn pd=$pd st=$st] $(date -u +%T)"
  ./portal_query.sh "p$pid" "$sn" "$pd" "$st"
  sleep 6
done < t3b_list2.tsv
echo DONE
