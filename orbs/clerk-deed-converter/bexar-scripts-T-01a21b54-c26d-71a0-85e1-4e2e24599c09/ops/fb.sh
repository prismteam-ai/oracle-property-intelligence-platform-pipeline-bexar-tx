#!/bin/bash
# usage: fb.sh <aws s3 args...>; bucket in $B
export AWS_CONFIG_FILE=$HOME/.config/bexar/aws.config
set -a; . ~/.config/bexar/filebase.env; set +a
export AWS_ACCESS_KEY_ID="$FILEBASE_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$FILEBASE_SECRET_KEY"
export B="$FILEBASE_BUCKET"
exec ~/.local/bin/aws --endpoint-url https://s3.filebase.com --region us-east-1 "$@"
