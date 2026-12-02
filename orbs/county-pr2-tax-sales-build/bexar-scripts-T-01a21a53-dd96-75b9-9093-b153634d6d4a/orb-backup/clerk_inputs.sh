#!/bin/bash
# Download transfer/clerk-out, check every sha256 against MANIFEST.txt, extract into ~/incoming/clerk/x, delete the parts.
set -o pipefail
D=~/incoming/clerk; S=/home/user/workspace/.amp/in/orb-backup/s3.sh; B=$(grep FILEBASE_BUCKET ~/.config/bexar/filebase.env | cut -d= -f2)
L=$D/inputs.log; [ -e $D/INPUTS-DONE ] || [ -e $D/INPUTS-FAILED ] && exec sleep infinity
$S configure set default.s3.max_concurrent_requests 32 >/dev/null 2>&1
$S s3 cp --recursive s3://$B/transfer/clerk-out/ $D/parts/ --exclude MANIFEST.txt --only-show-errors >> $L 2>&1 || { echo download failed > $D/INPUTS-FAILED; exec sleep infinity; }
cd $D/parts && grep -v '^#' ../MANIFEST.txt | awk -F'\t' '{print $2"  "$1}' | sha256sum -c --quiet >> $L 2>&1 || { echo sha256 mismatch > $D/INPUTS-FAILED; exec sleep infinity; }
n=$(grep -vc '^#' ../MANIFEST.txt); [ $(ls | wc -l) -eq $n ] || { echo "part count $(ls|wc -l) != $n" > $D/INPUTS-FAILED; exec sleep infinity; }
echo "$(date -u +%FT%TZ) $n parts verified" >> $L
mkdir -p $D/x && cat $(ls | sort) | tar -x -C $D/x >> $L 2>&1 || { echo tar failed > $D/INPUTS-FAILED; exec sleep infinity; }
cd $D && rm -rf parts; echo "$(date -u +%FT%TZ) extracted; free $(df -h / | tail -1 | awk '{print $4}')" >> $L; touch $D/INPUTS-DONE; exec sleep infinity
