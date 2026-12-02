#!/bin/bash
# Upload run2/tables-import.car (root = tables root, built by tables-car.mjs) with metadata import=car.
L=$HOME/bexar-data/import-tables.log; T=baguqeeraziocumubapkxljdmxjopp72clnf52cf47agw56kcdsq3hhaqyh4q; K=atlas/TX/bexar/county/$T.tables.import.car
[ -f ~/bexar-data/import-tables.copied ] && exec sleep infinity
set -a; . ~/.config/bexar/.secrets-filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY" AWS_DEFAULT_REGION=us-east-1
A="$HOME/.local/bin/aws --endpoint-url https://s3.filebase.com"
echo "$(date -u +%FT%TZ) upload start" >>$L
$A s3 cp "$HOME/bexar-data/converted/_work/publish/county/run2/tables-import.car" "s3://$FILEBASE_BUCKET/$K" --metadata import=car --only-show-errors 2>&1 | sed -E 's#https?://[^ ]+#<url>#g' >>$L
echo "$(date -u +%FT%TZ) upload exit ${PIPESTATUS[0]}" >>$L
$A s3api head-object --bucket "$FILEBASE_BUCKET" --key "$K" --query '{M:Metadata,L:ContentLength}' >>$L 2>&1
touch ~/bexar-data/import-tables.copied; exec sleep infinity
