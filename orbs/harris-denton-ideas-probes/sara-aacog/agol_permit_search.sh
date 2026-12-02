#!/bin/bash
# Reconstructed from inline commands run in thread T-01a22e4c-98ca-7058-a9d8-7ba65ae2cd51.
# Searches ArcGIS Online for permit/OSSF/septic/floodplain items in the Bexar County, SARA and AACOG orgs/accounts.
UA="ElephantAtlasFeasibility/1.0 (research; contact via elephant.xyz)"
enc(){ python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$1"; }
for org in 8onVmslF2KXErTHT Eb8y2VjBgkqbQJwk; do   # Bexar County, SARA
  for q in permit culvert driveway floodplain septic OSSF sewage; do
    echo "## $org $q"; curl -s -A "$UA" "https://www.arcgis.com/sharing/rest/search?q=$(enc "$q orgid:$org")&num=20&f=json" | jq -r '"total=\(.total)", (.results[]|"  \(.type) | \(.title) | \(.url // .id)")'; sleep 0.5
  done
done
for o in aacogjlus AACOGCLI23 og18443; do   # AACOG accounts
  echo "## owner:$o"; curl -s -A "$UA" "https://www.arcgis.com/sharing/rest/search?q=owner:$o&num=100&f=json" | jq -r '.results[]|"  \(.type) | \(.title)"'; sleep 0.5
done
