#!/bin/bash
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY"
exec ~/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 "$@"
