#!/bin/bash
# usage: oai_harvest.sh SET OUTPREFIX  (polite: 3s between requests)
set=$1; out=$2; i=0
url="https://texashistory.unt.edu/oai/?verb=ListRecords&metadataPrefix=oai_dc&set=$set"
while [ -n "$url" ]; do
  curl -s -A 'Mozilla/5.0 (Bexar permits research; polite)' -o ${out}_$i.xml "$url"
  tok=$(tr -d '\n' < ${out}_$i.xml | grep -oE '<resumptionToken[^>]*>[^<]+</resumptionToken>' | sed -E 's/<[^>]+>//g')
  [ -n "$tok" ] && url="https://texashistory.unt.edu/oai/?verb=ListRecords&resumptionToken=$tok" || url=""
  i=$((i+1)); sleep 3
done
echo "$set pages=$i"
