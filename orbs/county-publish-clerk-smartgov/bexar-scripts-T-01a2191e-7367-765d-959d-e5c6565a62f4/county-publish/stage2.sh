#!/bin/bash
# Stage 2 for run2: wait for stage 1, gate on READY.json, then upload_county.sh (CAR, tables, readback),
# then the CAR as one file to the Filebase bucket (its CID is the page's `car`). Logs to ~/bexar-data/stage2.log.
set -uo pipefail
OUT=$HOME/bexar-data/converted/_work/publish/county/run2; L=$HOME/bexar-data/stage2.log
B=$HOME/code/oracle-bexar-convert/bexar-convert
ts() { date -u +%FT%TZ; }
[ -f $HOME/bexar-data/stage2.done ] && exec sleep infinity
[ -f $HOME/bexar-data/stage2.stopped ] && exec sleep infinity
until [ -f $HOME/bexar-data/stage1.done ] || [ -f $OUT/FAILED.json ]; do sleep 30; done
[ -f $OUT/FAILED.json ] && { echo "$(ts) STOP: stage 1 FAILED.json" >>$L; touch $HOME/bexar-data/stage2.stopped; exec sleep infinity; }
python3 -I - "$OUT/READY.json" >>$L 2>&1 <<'PY' || { echo "$(ts) STOP: READY.json gate failed" >>$L; touch $HOME/bexar-data/stage2.stopped; exec sleep infinity; }
import json,sys; r=json.load(open(sys.argv[1])); s=r['steps']
ok = (s['merge']['output_properties']==748618 and s['merge']['kept_published']==709970 and s['merge']['gap_added']==38648
  and s['validate_group']['exit']==0 and s['validate_group']['error_rows']==0 and s['validate_group']['properties']==748618
  and s['hash']['exit']==0 and s['hash']['packed']==748618 and s['hash']['not_packed']==0
  and s['validate_car']['exit']==0 and s['validate_car']['valid'] and all(v==0 for v in s['validate_car']['checks'].values())
  and s['validate_car']['properties']==748618 and r['atlas_page']['other_groups_unchanged'])
print('gate', ok, s['hash']['root'], s['export_tables']['root']); sys.exit(0 if ok else 1)
PY
echo "$(ts) gate ok; upload_county.sh" >>$L
bash $B/publish/upload_county.sh $OUT >>$L 2>&1 || { echo "$(ts) STOP: upload_county.sh failed" >>$L; touch $HOME/bexar-data/stage2.stopped; exec sleep infinity; }
ROOT=$(python3 -I -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['hash']['root'])")
KEY="atlas/TX/bexar/county/$ROOT.car"
echo "$(ts) single-file CAR -> bucket $KEY" >>$L
for w in 0 900 1800 3600; do
  [ $w -gt 0 ] && { echo "$(ts) s3 retry in $w s" >>$L; sleep $w; }
  $HOME/.local/bin/fb s3 cp "$OUT/bexar-county.car" "s3://\$BUCKET/$KEY" --only-show-errors >>$L 2>&1 && break
done
$HOME/.local/bin/fb s3api head-object --bucket '$BUCKET' --key "$KEY" --query '{Metadata:Metadata,ContentLength:ContentLength}' > $OUT/car-object.json 2>>$L
cat $OUT/car-object.json >>$L
python3 -I -c "import json,sys;d=json.load(open('$OUT/car-object.json'));sys.exit(0 if d['Metadata'].get('cid') or d['Metadata'].get('Cid') else 1)" \
  || { echo "$(ts) STOP: bucket object has no CID" >>$L; touch $HOME/bexar-data/stage2.stopped; exec sleep infinity; }
echo "$(ts) stage2 done" >>$L; touch $HOME/bexar-data/stage2.done; exec sleep infinity
