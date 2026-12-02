#!/usr/bin/env bash
# Bexar city-permits track: captures -> records -> BCAD link -> CLI 2 transform -> validate.
# No hash, upload or publication. Usage:
#   run-samples.sh <work-root> <county-tables-dir> [leon-valley-rows-per-pdf]
# <work-root>/samples holds the captures (smartgov/ leon-valley/ cloudpermit/ swq/);
# <county-tables-dir> holds the published county-group parcel/address/address_has_parcel/property Parquet.
# Env: ELEPHANT_CLI (Elephant CLI 2 binary), PYTHON (interpreter with pdfplumber + pyarrow),
#      LEON_VALLEY_SEED (pilot seed CSV), SWQ_IDS (comma-separated OBJECTIDs),
#      ATLAS_TABLES (county_address/county_address_has_parcel/county_parcel Parquet, read-only).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$1"; TABLES="$2"; LV_PER_PDF="${3:-6}"
E="${ELEPHANT_CLI:?set ELEPHANT_CLI to the Elephant CLI 2 binary}"
PY="${PYTHON:-python3}"
W="$ROOT/work"; mkdir -p "$W/link" "$W/pkg/pi" "$W/pkg/seed" "$W/t" "$W/out"

"$PY" -I "$HERE/extract/extract_records.py" --samples "$ROOT/samples" \
  --leon-valley-seed "${LEON_VALLEY_SEED:?}" --swq-ids "${SWQ_IDS:-}" --out "$W/records.jsonl"
"$PY" -I "$HERE/link/link_bcad.py" --records "$W/records.jsonl" --out-dir "$W/link" --leon-valley-per-pdf "$LV_PER_PDF" \
  --atlas-tables "${ATLAS_TABLES:?set ATLAS_TABLES to the local published county Parquet copy}" > "$W/link/stats.json"
"$PY" -I "$HERE/prepare/build_inputs.py" --linked "$W/link/linked.jsonl" --county-tables "$TABLES" --out-dir "$W/inputs"

cp "$HERE/transform/handler.js" "$W/pkg/pi/handler.js"
cp "$HERE/transform/seed-handler.js" "$W/pkg/seed/handler.js"
rm -f "$W/pi.zip" "$W/seed.zip"
(cd "$W/pkg/pi" && zip -q -X "$W/pi.zip" handler.js)
(cd "$W/pkg/seed" && zip -q -X "$W/seed.zip" handler.js)

rm -rf "$W/out" "$W/t" && mkdir -p "$W/out" "$W/t"
: > "$W/transform.log"
# Exit 2 = the command could not run (e.g. the lexicon manifest answered 5xx): retry,
# bounded. Exit 1 = the input failed its checks: never retried.
cli() {
  local rc
  for attempt in 1 2 3; do
    rc=0; "$E" "$@" >>"$W/transform.log" 2>&1 || rc=$?
    [ "$rc" -ne 2 ] && return "$rc"
    echo "retry $attempt after exit 2: $*" >>"$W/transform.log"; sleep $((attempt * 5))
  done
  return "$rc"
}
for z in "$W"/inputs/*.zip; do
  pid="$(basename "$z" .zip)"
  cli transform --input-zip "$z" --transform-zip "$W/pi.zip" --data-group "Property Improvement" \
    --output-zip "$W/t/$pid-pi.zip"
  if ! unzip -l "$W/t/$pid-pi.zip" 2>/dev/null | grep -q 'property_improvement_1.json'; then
    echo "$pid no-property-improvement (all permits out of scope)" >>"$W/transform.log"; continue
  fi
  cli transform --input-zip "$z" --transform-zip "$W/seed.zip" --data-group Seed \
    --output-zip "$W/t/$pid-seed.zip"
  mkdir -p "$W/out/$pid"
  unzip -q -o -j "$W/t/$pid-seed.zip" -d "$W/out/$pid"
  unzip -q -o -j "$W/t/$pid-pi.zip" -d "$W/out/$pid"
done
"$E" validate "$W/out" --output-csv "$W/validate-errors.csv"
