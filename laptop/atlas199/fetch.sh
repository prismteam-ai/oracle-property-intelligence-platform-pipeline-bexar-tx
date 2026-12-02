#!/bin/bash
# Read-only copy of Atlas tables: County group (main, #197) and property_improvement (#199 head 583e5635), by part CID.
cd "$(dirname "$0")"
fetch() { name=$1 cid=$2
  [ -s "$name.parquet" ] && { echo "$name have"; return 0; }
  for gw in https://ipfs.filebase.io https://ipfs.io https://dweb.link https://gateway.pinata.cloud; do
    if curl -fsSL -m 1800 -o "$name.parquet.part" "$gw/ipfs/$cid" && [ -s "$name.parquet.part" ]; then
      mv "$name.parquet.part" "$name.parquet"; echo "$name $cid $(stat -f %z $name.parquet) $gw $(shasum -a 256 $name.parquet | cut -c1-16)"; return 0; fi
  done; echo "$name $cid FAILED"; }
fetch county_property bafybeicgyvd7b2olilmqxadqfkcsmofyi3odfgqqz3knhkah44dx3sibii &
fetch county_parcel bafybeic6jo4aqc6f4srca6e7bpnxhuvtdv4cvjme4vwphbjnfvjuj4jp6q &
fetch county_properties bafybeidjglyjtdqobeeptcc2sysp23fzjld7zvt4qiabxzp2n6wck6umpi &
wait
fetch pi199_parcel bafybeiavx25mcipj3cnljuyhbahm24dz27kykl43lwvxeysgbmf664rvpi &
fetch pi199_properties bafybeihc45xso5tenp4lhs542sx3af32q7xmakldiu5lz6tt56nif4o6ba &
wait; echo DONE
