#!/bin/bash
# Package BuildSA pre-2020 progress: raw CSVs+receipts, state, logs, links vs #202. Prints status JSON lines.
# Uploads transfer/buildsa-pre2020-<newest>_<oldest>.tgz only when the set of finished years changed.
set -e
B=/home/user/workspace/.amp/in/orb-backup; A=$B/aca; O=/home/user/workspace/buildsa/pre2020
yrs=$(ls $O/year-*.done 2>/dev/null | sed -E 's/.*year-([0-9]+).done/\1/' | sort -n)
[ -z "$yrs" ] && { echo '{"status":"no finished year yet"}'; exit 0; }
old=$(echo "$yrs" | head -1); new=$(echo "$yrs" | tail -1); tag="${new}_${old}"
echo "{\"finished_years\":\"$(echo $yrs | tr ' ' ',')\",\"stopped\":\"$(cat $O/STOPPED 2>/dev/null)\",\"alldone\":\"$(cat $O/ALLDONE 2>/dev/null)\"}"
[ -f $A/last_pkg ] && [ "$(cat $A/last_pkg)" = "$tag" ] && { echo '{"status":"no new finished year since last upload"}'; exit 0; }
P=$A/pkg-pre2020; rm -rf $P; mkdir -p $P/raw $P/links
for y in $yrs; do cp $O/raw/Building_${y}-* $P/raw/ 2>/dev/null || true; done
cp $O/state.json $O/run.log $O/runner.out $P/
files=$(ls $P/raw/*.csv 2>/dev/null | grep -v receipt || true)
$B/venv-pq/bin/python -I $A/link_buildsa.py $A/tools/permits-issuers-tools/buildsa_estimate.py $B/arch/pq/situs.parquet $B/arch/pq202/pi.parquet $B/arch/pq202/property.parquet $P/links $files > $P/links/summary.json
rows=$(python3 -I -c "import json,sys;d=json.load(open(sys.argv[1]))['done'];print(sum(v['rows'] for k,v in d.items()))" $O/state.json)
cp $A/pkg-hole/README.txt $P/README-method.txt
T=/home/user/workspace/buildsa-pre2020-$tag.tgz; tar -czf $T -C $P .
sha=$(sha256sum $T | cut -d' ' -f1); bytes=$(stat -c %s $T)
for i in 1 2 3; do $B/venv-pq/bin/python -I $B/s3get.py put transfer/buildsa-pre2020-$tag.tgz $T >/dev/null 2>&1 && break; sleep 15; done
echo "$tag" > $A/last_pkg
echo "{\"uploaded\":\"transfer/buildsa-pre2020-$tag.tgz\",\"bytes\":$bytes,\"sha256\":\"$sha\",\"windows_done\":$(python3 -I -c "import json,sys;print(len(json.load(open(sys.argv[1]))['done']))" $O/state.json),\"rows\":$rows,\"links\":$(cat $P/links/summary.json)}"
