#!/usr/bin/env bash
# Writes $OUT/props/<bcad_prop_id>/*.json (the layout `validate` and `hash` take as a directory).
# Transform prepared ZIPs with Elephant CLI 2, add the property's exact Seed group, validate.
# Usage: run-transform.sh <prepared-dir> <out-dir>   (ELEPHANT_CLI = path to the CLI 2 binary)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI="${ELEPHANT_CLI:?set ELEPHANT_CLI to the Elephant CLI 2 binary}"
mkdir -p "$2/props" "$2/zips"; IN="$(cd "$1" && pwd)"; OUT="$(cd "$2" && pwd)"
PKG="$OUT/transform-v2.zip"; rm -f "$PKG"; (cd "$HERE/../transform" && zip -qX "$PKG" handler.js)
MANIFEST="$OUT/manifest.json"
curl -fsS -o "$MANIFEST" https://lexicon.elephant.xyz/api/manifest
SEED_CID=$(python3 -I -c "import json,sys;print(json.load(open(sys.argv[1]))['Seed']['ipfsCid'])" "$MANIFEST")
for z in "$IN"/*.zip; do
  pid=$(basename "$z" .zip); d="$OUT/props/$pid"; rm -rf "$d"; mkdir -p "$d"
  "$CLI" transform --input-zip "$z" --transform-zip "$PKG" --data-group "Property Improvement" --output-zip "$OUT/zips/$pid.zip" >/dev/null
  (cd "$d" && unzip -q "$OUT/zips/$pid.zip" && mv data/*.json . && rmdir data)
  python3 -I "$HERE/add-seed.py" "$z" "$d" "$SEED_CID"
done
echo "seed data group: $SEED_CID"
