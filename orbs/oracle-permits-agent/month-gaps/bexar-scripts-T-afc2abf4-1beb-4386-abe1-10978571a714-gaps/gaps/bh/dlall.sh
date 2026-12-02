#!/bin/bash
# dlall.sh list.tsv : download each packet sequentially via fetch.sh
while read u; do f=pdf/$(basename "$u"); bash /home/user/workspace/repo/.amp/in/orb-backup/gaps/bh/fetch.sh "$u" "$f"; done < "$1"
echo DONE
