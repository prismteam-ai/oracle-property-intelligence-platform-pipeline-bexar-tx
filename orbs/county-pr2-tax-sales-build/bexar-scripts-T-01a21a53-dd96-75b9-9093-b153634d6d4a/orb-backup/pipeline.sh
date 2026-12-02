#!/bin/bash
# County PR #2 build after conversion: finalize (full merge, validate, hash, CAR checks, export-tables), uploads, readback.
# Uploads start only when the CAR passed its six checks AND the counts add up; any failure stops before uploading.
set -u
B=~/code/oracle-bexar-convert/bexar-convert
W=~/bexar-data/converted/_work
OUT=$W/publish/county/pr2
S=/home/user/workspace/.amp/in/orb-backup/s3.sh
HERE=/home/user/workspace/.amp/in/orb-backup
. ~/.config/bexar/filebase.env
K="s3://$FILEBASE_BUCKET/atlas/TX/bexar/county"
mkdir -p "$OUT"
LOG=$OUT/pipeline.log
say() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
fail() { say "FAILED: $*"; echo "$*" > "$OUT/PIPELINE-FAILED"; exec sleep infinity; }
rm -f "$OUT/PIPELINE-FAILED" "$OUT/PIPELINE-DONE"

say "waiting for the BCAD runner to finish"
until python3 -c "
import json,sys;t=json.load(open('/home/user/bexar-data/converted/progress.json'))['tracks']['bcad']
sys.exit(0 if t['pending']==0 and t['in_flight']==0 and t.get('retry_later',0)==0 else 1)"; do sleep 20; done
sleep 70  # one more progress tick so the ledger is complete
amp orb service stop bcad-runner >> "$LOG" 2>&1
say "BCAD ledger: $(python3 -c "
import json,collections;print(dict(collections.Counter(json.loads(l)['status'] for l in open('/home/user/bexar-data/converted/bcad/ledger.jsonl'))))")"
python3 -c "
import json,sys;ids={json.loads(l)['id'] for l in open('/home/user/bexar-data/converted/bcad/ledger.jsonl')};sys.exit(0 if len(ids)==748614 else 1)" \
  || fail "BCAD ledger does not cover all 748,614 captured accounts"
say "deleting raw captures (converted; the originals stay in Filebase transfer/county2)"
rm -rf ~/bexar-data/bcad/captures

say "finalize start"
GH_TOKEN=$(cat ~/.config/bexar/gh-token) python3 -I $B/publish/finalize_county.py --out "$OUT" \
  --published $W/publish/published-county/rebuilt --keep $W/publish/county/keep.json \
  --gap ~/bexar-data/bcad/account-list/in-list-not-published.txt --merge merge_full_county.py > "$OUT/finalize.log" 2>&1 &
FIN=$!
cleaned=0; uploading=0
while kill -0 $FIN 2>/dev/null || [ $uploading = 0 ]; do
  if [ $cleaned = 0 ] && grep -q ' hash$' "$OUT/finalize.log"; then
    say "group validated; deleting merge inputs (bcad/props, tax-office/props, rebuilt/props) for disk"
    rm -rf ~/bexar-data/converted/bcad/props ~/bexar-data/converted/tax-office/props $W/publish/published-county/rebuilt/props
    cleaned=1
  fi
  if [ $uploading = 0 ] && [ -s "$OUT/car-validate.json" ] && grep -q ' export-tables$' "$OUT/finalize.log"; then
    python3 -I - "$OUT" <<'EOF' >> "$LOG" 2>&1 || fail "counts or CAR checks do not add up (see pipeline.log)"
import json, sys
o = sys.argv[1]
m = json.load(open(f"{o}/merge-report.json")); h = json.load(open(f"{o}/hash.json")); v = json.load(open(f"{o}/car-validate.json"))
nk = json.load(open("/home/user/bexar-data/converted/_work/publish/county/not-kept.json"))
keep = json.load(open("/home/user/bexar-data/converted/_work/publish/county/keep.json"))
drop = sum(len(v2) for k2, v2 in nk.items() if k2.startswith("drop_")); held = len(nk["hold_new_2027_account"])
kept = m.get("kept_bcad_record", 0) + m["kept_published_record_count"]; added = m.get("gap_bcad_record", 0)
ok = (v.get("valid") is True and all(x == 0 for x in (v.get("errors") or {}).values())
      and h.get("packed") == h.get("properties") == m["output_properties"] and h.get("not_packed") == 0
      and kept == len(keep) == 709970 and len(keep) + drop + held == 729119 and kept + added == m["output_properties"]
      and v.get("properties") == m["output_properties"])
print(json.dumps({"before": 729119, "kept": kept, "added": added, "dropped": drop, "held": held,
                  "after": m["output_properties"], "car_checks": v.get("errors"), "packed": h.get("packed"),
                  "not_packed": h.get("not_packed"), "ok": ok}))
sys.exit(0 if ok else 1)
EOF
    ROOT=$(python3 -c "import json;print(json.load(open('$OUT/hash.json'))['car']['root'])")
    rm -rf "$OUT/hashed"
    say "CAR checks pass, counts add up; uploading $ROOT.car and $ROOT.import.car in parallel"
    ( $S s3 cp "$OUT/bexar-county.car" "$K/$ROOT.car" --only-show-errors && say "uploaded $ROOT.car" || say "UPLOAD FAILED $ROOT.car" ) &
    U1=$!
    ( $S s3 cp "$OUT/bexar-county.car" "$K/$ROOT.import.car" --metadata import=car --only-show-errors && say "uploaded $ROOT.import.car" || say "UPLOAD FAILED $ROOT.import.car" ) &
    U2=$!
    uploading=1
  fi
  if ! kill -0 $FIN 2>/dev/null && [ $uploading = 0 ]; then break; fi
  sleep 15
done
wait $FIN; code=$?
[ $code = 0 ] && [ -f "$OUT/READY.json" ] || fail "finalize exit $code: $(cat $OUT/FAILED.json 2>/dev/null | head -c 600)"
[ $uploading = 1 ] || fail "finalize finished but the upload gate never opened"
TROOT=$(python3 -c "import json;print(json.load(open('$OUT/READY.json'))['steps']['export_tables']['root'])")
say "tables root $TROOT; building tables import CAR"
node $HERE/tables-car.mjs "$OUT/tables" "$TROOT" "$OUT/tables-import.car" >> "$LOG" 2>&1 || fail "tables import CAR"
$S s3 cp "$OUT/tables-import.car" "$K/$TROOT.tables.import.car" --metadata import=car --only-show-errors \
  && say "uploaded $TROOT.tables.import.car" || fail "tables import upload"
wait $U1 $U2
grep -q "UPLOAD FAILED" "$LOG" && fail "an archive upload failed"
for k in "$ROOT.car" "$ROOT.import.car" "$TROOT.tables.import.car"; do
  $S s3api head-object --bucket "$FILEBASE_BUCKET" --key "atlas/TX/bexar/county/$k" --query '{L:ContentLength,M:Metadata}' --output json > "$OUT/head-$k.json" 2>&1
  say "head $k: $(tr -d '\n ' < $OUT/head-$k.json)"
done
python3 -I - "$OUT/head-$ROOT.car.json" "$OUT/car-cid.txt" <<'EOF' >> "$LOG" 2>&1 || fail "car object CID"
import base64, json, sys
m = json.load(open(sys.argv[1]))["M"]; q = m.get("cid") or m.get("Cid")
A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
n = 0
for ch in q: n = n * 58 + A.index(ch)
raw = n.to_bytes(34, "big")
c = "b" + base64.b32encode(bytes([1, 0x70]) + raw).decode().lower().rstrip("=") if q.startswith("Qm") else q
open(sys.argv[2], "w").write(c + "\n"); print("car object CID", q, "->", c)
EOF
AUTH=$(printf '%s:%s:%s' "$FILEBASE_ACCESS_KEY" "$FILEBASE_SECRET_KEY" "$FILEBASE_BUCKET" | base64 -w0)
for c in "$ROOT" "$TROOT" bafkreiaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; do
  for i in $(seq 1 40); do
    r=$(curl -sS -m 120 -X POST -H "Authorization: Bearer $AUTH" "https://rpc.filebase.io/api/v0/pin/ls?arg=$c&type=all" 2>&1)
    echo "$r" | grep -q recursive && break
    [ "${c:0:7}" = bafkrei ] && break
    sleep 30
  done
  say "pin/ls $c: $(echo "$r" | head -c 300)"
done
grep -q "pin/ls $ROOT: .*recursive" "$LOG" && grep -q "pin/ls $TROOT: .*recursive" "$LOG" || fail "a root is not pinned"
say "readback"
python3 -I $HERE/readback.py "$ROOT" "$TROOT" > "$OUT/readback.txt" 2>&1 || fail "readback: $(tail -3 $OUT/readback.txt)"
cat "$OUT/readback.txt" >> "$LOG"
say "DONE"; touch "$OUT/PIPELINE-DONE"
exec sleep infinity
