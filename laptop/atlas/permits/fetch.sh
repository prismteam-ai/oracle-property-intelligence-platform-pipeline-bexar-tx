#!/bin/bash
# Read-only copy of published Atlas tables (TX/bexar/county + property_improvement), by part CID.
cd "$(dirname "$0")"
fetch() { name=$1 cid=$2
  for gw in https://ipfs.io https://dweb.link https://gateway.pinata.cloud; do
    if curl -fsSL -m 1800 -o "$name.parquet.part" "$gw/ipfs/$cid" && [ -s "$name.parquet.part" ]; then
      mv "$name.parquet.part" "$name.parquet"; echo "$name $cid $(stat -f %z $name.parquet) $gw $(shasum -a 256 $name.parquet | cut -c1-16)"; return 0; fi
  done; echo "$name $cid FAILED"; }
fetch county_address bafybeibdgesiuhecepjpfgc7mkujxk2f43qljm6jeycimh4hijpvth5kim &
fetch county_address_has_parcel bafybeidus6otxqi3kqfow75doo5mid3x223qwbsixj6skq2tjiiucypkgu &
fetch county_parcel bafybeifefcvalduxygf4w4yrdsr42o7hcaril5cqcllap2iafydjiludrq &
fetch county_property bafybeiheqv4onvfdvl46wvwkh3hj46fky7qc5atp525ifyqajbxihgrahe &
fetch pi_property_improvement bafybeichlu5kr72medrcbpl7cx5kvmjvxikgtorqw7dw4cgzrcuohpugne &
wait; echo DONE
