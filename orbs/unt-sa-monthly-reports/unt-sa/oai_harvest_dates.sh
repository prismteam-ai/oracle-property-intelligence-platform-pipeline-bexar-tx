#!/bin/bash
# usage: oai_harvest_dates.sh SET FROM UNTIL OUTPREFIX (3s pacing)
set=$1; out=$4; i=0
url="https://texashistory.unt.edu/oai/?verb=ListRecords&metadataPrefix=oai_dc&set=$set&from=$2&until=$3"
while [ -n "$url" ]; do
  curl -s -A 'Mozilla/5.0 (Bexar permits research; polite)' -o ${out}_$i.xml "$url"
  tok=$(tr -d '\n' < ${out}_$i.xml | grep -oE '<resumptionToken[^>]*>[^<]+</resumptionToken>' | sed -E 's/<[^>]+>//g')
  [ -n "$tok" ] && url="https://texashistory.unt.edu/oai/?verb=ListRecords&resumptionToken=$tok" || url=""
  i=$((i+1)); sleep 3
done
echo "pages=$i"
