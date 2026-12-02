#!/usr/bin/env bash
# Catalog crawls and small downloads for the San Antonio permit-source search.
# Collected from the one-line curl commands this thread ran interactively; output under $OUT.
set -euo pipefail
OUT=${OUT:-/home/user/sa/raw}
mkdir -p "$OUT"/{ckan,arcgis,fire,legistar,bexar_swq,saws}

# COSA CKAN catalog (data.sanantonio.gov)
curl -s -m 60 -o "$OUT/ckan/package_list.json" 'https://data.sanantonio.gov/api/3/action/package_list'
curl -s -m 60 -o "$OUT/ckan/current_package_list_with_resources.json" \
  'https://data.sanantonio.gov/api/3/action/current_package_list_with_resources?limit=1000'

# COSA ArcGIS Online org g1fRTDLeMgspWrYp (1,645 items, 100 per page)
for s in $(seq 1 100 1601); do
  curl -s -m 30 -o "$OUT/arcgis/search_$s.json" \
    "https://www.arcgis.com/sharing/rest/search?q=orgid:g1fRTDLeMgspWrYp&num=100&start=$s&f=json"
done
# "Street Name Changes_2" group layer item data
curl -s -m 30 -o "$OUT/arcgis/snc_item_data.json" \
  'https://www.arcgis.com/sharing/rest/content/items/4e839966bc0e487bb2003906faed7b7e/data?f=json'

# SAWS ArcGIS org
curl -s -m 30 -o "$OUT/saws/saws_search.json" 'https://www.arcgis.com/sharing/rest/search?q=orgid:g7IVOf0Gf9OkqkzV&num=100&f=json'

# SAFD fire inspections CSV (CKAN redirects to a signed S3 URL)
curl -sL -m 300 -D "$OUT/fire/hdr2.txt" -o "$OUT/fire/fire_inspections.csv" \
  'https://data.sanantonio.gov/dataset/bde82e26-feac-466d-9b4a-16f98414fbad/resource/f368f9d8-f5fa-4c0e-b661-46fd4534d21c/download/fire_inspections.csv'

# Legistar: COSA street-name-change ordinances (inputs to relink_renames.py)
curl -s -m 60 -o "$OUT/legistar/m1.json" \
  "https://webapi.legistar.com/v1/sanantonio/matters?\$filter=substringof('street%20name',MatterTitle)&\$top=1000"
i=0
for q in "street%20name%20change" "street%20name" "renam" "name%20change" "memorial%20street"; do
  i=$((i+1)); curl -s -m 60 -o "$OUT/legistar/q$i.json" \
    "https://webapi.legistar.com/v1/sanantonio/matters?\$filter=substringof('$q',MatterTitle)&\$top=1000"
done
i=10
for q in "Rosa%20Parks" "Claude%20Black" "Martin%20Luther%20King%20Dr" "Clubhouse" "World%20Heritage%20Trail" "Mel%20Waiters" "Cesar%20Chavez" "Durango"; do
  i=$((i+1)); curl -s -m 60 -o "$OUT/legistar/q$i.json" \
    "https://webapi.legistar.com/v1/sanantonio/matters?\$filter=substringof('$q',MatterTitle)&\$top=200"
done

# Bexar County SWQ stormwater permits (inputs to swq_pip.py), with receipts
U='https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query'
for off in 0 1000 2000 3000; do
  curl -s -m 120 -G "$U" -d where=1=1 -d outFields='*' -d outSR=4326 -d returnGeometry=true \
    -d resultOffset=$off -d resultRecordCount=1000 -d orderByFields=OBJECTID -d f=json \
    -o "$OUT/bexar_swq/page_$off.json"
  python3 -I -c "
import json,hashlib,datetime,sys
p=sys.argv[1]; b=open(p,'rb').read()
print(json.dumps({'url':sys.argv[2],'params':{'where':'1=1','outFields':'*','outSR':'4326','returnGeometry':'true','resultOffset':int(sys.argv[3]),'resultRecordCount':1000,'orderByFields':'OBJECTID','f':'json'},'utc':datetime.datetime.now(datetime.UTC).isoformat(),'sha256':hashlib.sha256(b).hexdigest(),'path':p}))" \
    "$OUT/bexar_swq/page_$off.json" "$U" "$off" >> "$OUT/bexar_swq/receipts.jsonl"
done
