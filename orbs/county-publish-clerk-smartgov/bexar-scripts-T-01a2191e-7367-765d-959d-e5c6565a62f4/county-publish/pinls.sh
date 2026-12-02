#!/bin/bash
# pin/ls on Filebase Kubo RPC for one CID; token = base64(key:secret:bucket), never printed.
set -a; . ~/.config/bexar/.secrets-filebase.env; set +a
T=$(printf '%s:%s:%s' "$FILEBASE_ACCESS_KEY" "$FILEBASE_SECRET_KEY" "$FILEBASE_BUCKET" | base64 -w0)
curl -sS -m 60 -X POST -H "Authorization: Bearer $T" -w '\nHTTP %{http_code}\n' "https://rpc.filebase.io/api/v0/pin/ls?arg=$1&type=all"
