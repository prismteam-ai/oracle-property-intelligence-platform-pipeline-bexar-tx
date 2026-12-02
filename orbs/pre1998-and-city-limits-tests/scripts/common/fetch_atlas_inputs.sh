#!/bin/bash
# Download public Atlas parquet inputs (County #197 parcel/property/address, #202 property_improvement parcel) from IPFS.
set -e
mkdir -p /home/user/bexar/atlas && cd /home/user/bexar/atlas
G=https://ipfs.filebase.io/ipfs
dl(){ curl -sSL -m 900 --retry 3 -o $1.parquet $G/$2 -w "$1 %{http_code} %{size_download}\n"; }
dl c_parcel   bafybeic6jo4aqc6f4srca6e7bpnxhuvtdv4cvjme4vwphbjnfvjuj4jp6q &
dl c_address  bafybeicvrf747jjs7rfjakerryaxo47r2heb2u3kxjbcmmi2q5yyszpy2m &
dl c_property bafybeicgyvd7b2olilmqxadqfkcsmofyi3odfgqqz3knhkah44dx3sibii &
dl pi_parcel  bafybeibqbzyzn7pz6ru7zqdiwpvz34yzb4nxkwlzvwwvwcun5wgzhheiga &
wait
# Python deps: uv venv /home/user/bexar/venv && uv pip install --python /home/user/bexar/venv/bin/python duckdb pyarrow shapely requests
