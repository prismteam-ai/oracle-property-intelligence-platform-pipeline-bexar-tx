#!/bin/bash
# Re-fetch the BCAD capture zips from Filebase (verified against MANIFEST sha256), untar captures into ~, drop the tars.
S=/home/user/workspace/.amp/in/orb-backup/s3.sh; . ~/.config/bexar/filebase.env; B="s3://$FILEBASE_BUCKET/transfer/county2"
L=~/incoming/redownload.log; : > $L
one() { f=$1 n=$2 sha=$3; d=~/incoming/$f; $S s3 cp "$B/$f/$n" "$d/$n" --only-show-errors && echo "$sha  $d/$n" | sha256sum -c --quiet || { echo "BAD $n" >> $L; return 1; }; }
export -f one; export S B L
awk '{print "bcad-orb",$1,$2}' ~/incoming/bcad-orb/MANIFEST.txt | xargs -P 12 -n 3 bash -c 'one "$0" "$1" "$2" && tar -x --no-same-owner --delay-directory-restore -C ~ -f ~/incoming/bcad-orb/$1 --wildcards "bexar-data/bcad/captures/*" && rm ~/incoming/bcad-orb/$1 && echo "ok $1" >> $L'
awk '{print "bcad-laptop",$1,$2}' ~/incoming/bcad-laptop/MANIFEST.txt | xargs -P 12 -n 3 bash -c 'one "$0" "$1" "$2" && echo "ok $1" >> $L'
grep -q BAD $L && { echo FAILED >> $L; exec sleep infinity; }
awk '{print $1}' ~/incoming/bcad-laptop/MANIFEST.txt | sort | sed "s|^|$HOME/incoming/bcad-laptop/|" | xargs cat | tar -x --no-same-owner --delay-directory-restore -C ~ --wildcards 'bexar-data/bcad/captures/*' && rm ~/incoming/bcad-laptop/*.part* && echo "laptop extracted" >> $L
python3 -I /home/user/workspace/.amp/in/orb-backup/check_zips.py ~/bexar-data/bcad/captures ~/bexar-data/bcad/receipts.jsonl >> $L 2>&1
echo DONE >> $L
exec sleep infinity
