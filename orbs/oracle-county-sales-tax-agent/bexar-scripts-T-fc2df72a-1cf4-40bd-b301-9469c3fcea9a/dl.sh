#!/bin/bash
# usage: dl.sh name cid
n=$1; c=$2
for g in https://gateway.pinata.cloud https://ipfs.io https://dweb.link https://4everland.io; do
  curl -sS -L -m 1800 --retry 2 -o "$n.parquet" "$g/ipfs/$c" && python3 -c "import pyarrow.parquet as pq,sys;pq.ParquetFile(sys.argv[1])" "$n.parquet" 2>/dev/null && { echo "$n ok $g"; exit 0; }
  echo "$n fail $g"; sleep 5
done
