#!/bin/zsh
# Package handler, transform every prepared input with Elephant CLI 2, add Seed, validate.
set -u
T=${CLERK_WORK:-/tmp/bexar-transform-clerk}; E=${ELEPHANT_CLI:-elephant-cli}
H=${0:A:h:h}/handler.js
cd $T && rm -rf transformed samples transform.zip && mkdir -p transformed samples pkg && cp $H pkg/handler.js && (cd pkg && zip -q ../transform.zip handler.js)
for z in inputs/[0-9]*.zip; do pid=${z:t:r}
  $E transform --input-zip $z --transform-zip transform.zip --data-group County --output-zip transformed/$pid.zip >/dev/null 2>transformed/$pid.err || { echo "TRANSFORM FAIL $pid"; head -5 transformed/$pid.err; continue; }
  python3 -I ${0:A:h}/assemble_seed.py $z transformed/$pid.zip samples/$pid
done
for d in samples/*; do $E validate $d --output-csv $d.errors.csv >/dev/null 2>&1; echo "${d:t} rc=$? rows=$(($(wc -l < $d.errors.csv)-1))"; done
$E validate samples --output-csv validate-errors.csv; echo "ALL rc=$?"
