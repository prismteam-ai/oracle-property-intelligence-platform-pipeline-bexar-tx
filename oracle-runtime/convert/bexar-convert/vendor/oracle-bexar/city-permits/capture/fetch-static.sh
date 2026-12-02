#!/usr/bin/env bash
# Plain-HTTP captures for the Bexar city-permits track (no challenge on these hosts,
# US egress). Each capture gets a receipt with the exact request and sha256.
#   fetch-static.sh <out-root> cloudpermit
#   fetch-static.sh <out-root> swq [resultOffset]        # 2,000 features per page
#   fetch-static.sh <out-root> leon-valley <seed.csv>     # request_identifier,pdf_url
set -euo pipefail
ROOT="$1"; WHAT="$2"
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
receipt() { # file request-json status
  python3 -I - "$1" "$2" "$3" <<'EOF'
import sys, json, hashlib, datetime
path, req, status = sys.argv[1], json.loads(sys.argv[2]), int(sys.argv[3])
b = open(path, "rb").read()
json.dump({"source_http_request": req, "http_status": status, "bytes": len(b),
           "sha256": hashlib.sha256(b).hexdigest(),
           "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat()},
          open(path.rsplit(".", 1)[0] + ".receipt.json", "w"), indent=1)
EOF
}
case "$WHAT" in
  cloudpermit)
    # Balcones Heights public records. The portal sends this search as transit+json;
    # the same endpoint answers plain JSON, which the lexicon's source_http_request can
    # state (POST + json + content-type application/json).
    mkdir -p "$ROOT/cloudpermit"
    BODY='{"domain-group-id":"US-TX05384","permit-types":["permit-type/B","permit-type/P"],"skip":0,"limit":50,"sort-condition":["submitted","desc"]}'
    URL=https://us.cloudpermit.com/api/command/public-records/search-applications
    code=$(curl -sS -m 60 -X POST "$URL" -H 'content-type: application/json' -H 'accept: application/json' \
      -H 'Accept-Language: en-US,en;q=0.9' -A "$UA" --data "$BODY" -o "$ROOT/cloudpermit/search-applications.json" -w '%{http_code}')
    receipt "$ROOT/cloudpermit/search-applications.json" \
      "{\"method\":\"POST\",\"url\":\"$URL\",\"headers\":{\"content-type\":\"application/json\"},\"json\":$BODY}" "$code"
    ;;
  swq)
    OFF="${3:-0}"; mkdir -p "$ROOT/swq"
    URL=https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query
    OUT="$ROOT/swq/swq-all.json"; [ "$OFF" != 0 ] && OUT="$ROOT/swq/swq-$OFF.json"
    code=$(curl -sS -m 60 -G "$URL" --data-urlencode 'where=1=1' --data-urlencode 'outFields=*' \
      --data-urlencode 'returnGeometry=true' --data-urlencode 'outSR=4326' --data-urlencode 'orderByFields=OBJECTID ASC' \
      $( [ "$OFF" != 0 ] && echo --data-urlencode "resultOffset=$OFF" ) --data-urlencode 'f=json' -A "$UA" -o "$OUT" -w '%{http_code}')
    MQS='"where":["1=1"],"outFields":["*"],"returnGeometry":["true"],"outSR":["4326"],"orderByFields":["OBJECTID ASC"],"f":["json"]'
    [ "$OFF" != 0 ] && MQS="$MQS,\"resultOffset\":[\"$OFF\"]"
    receipt "$OUT" "{\"method\":\"GET\",\"url\":\"$URL\",\"multiValueQueryString\":{$MQS}}" "$code"
    ;;
  leon-valley)
    SEED="$3"; mkdir -p "$ROOT/leon-valley"
    tail -n +2 "$SEED" | tr -d '\r' | while IFS=, read -r rid url; do
      out="$ROOT/leon-valley/$rid.pdf"
      code=$(curl -sS -m 120 -A "$UA" -o "$out" -w '%{http_code}' "$url")
      receipt "$out" "{\"method\":\"GET\",\"url\":\"$url\"}" "$code"
      sleep 1
    done
    ;;
  *) echo "unknown source $WHAT" >&2; exit 2 ;;
esac
