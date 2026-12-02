#!/bin/bash
# Transform every prepared sample with Elephant CLI 2, then validate each and the whole set.
# Usage: run_all.sh <transforms-dir> <prepared-dir> <out-dir> <cli>
set -u
T=$1; P=$2; O=$3; CLI=$4
rm -rf "$O"; mkdir -p "$O/zips" "$O/samples" "$O/logs"
(cd "$T" && zip -qj "$O/scripts.zip" ownerMapping.js structureMapping.js layoutMapping.js utilityMapping.js data_extractor.js)
for z in "$P"/*.zip; do
  id=$(basename "$z" .zip)
  if "$CLI" transform --input-zip "$z" --scripts-zip "$O/scripts.zip" --output-zip "$O/zips/$id.zip" > "$O/logs/$id.transform.log" 2>&1; then
    mkdir -p "$O/samples/$id" && unzip -qo "$O/zips/$id.zip" -d "$O/samples/$id.tmp" && mv "$O/samples/$id.tmp/data/"* "$O/samples/$id/" && rm -rf "$O/samples/$id.tmp"
    echo "$id transform ok"
  else
    echo "$id transform FAILED"; tail -5 "$O/logs/$id.transform.log"
  fi
done
"$CLI" validate "$O/samples" --output-csv "$O/errors.csv" > "$O/logs/validate.log" 2>&1; echo "validate exit $?"; tail -3 "$O/logs/validate.log"
echo "error rows: $(($(wc -l < "$O/errors.csv") - 1))"
