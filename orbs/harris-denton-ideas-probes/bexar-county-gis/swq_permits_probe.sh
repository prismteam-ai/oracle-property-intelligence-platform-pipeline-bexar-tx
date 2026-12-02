#!/bin/bash
# Reconstructed from inline commands run in thread T-01a22e4c-98ca-7058-a9d8-7ba65ae2cd51.
# Lists Bexar County public ArcGIS services and profiles the PW/SWQ_Permits layer (count, sample rows, date range, city and status breakdown).
UA="ElephantAtlasFeasibility/1.0 (research; contact via elephant.xyz)"
R=https://maps.bexar.org/arcgis/rest/services
curl -s -A "$UA" "$R?f=json" | jq -c '{folders,services:[.services[]?.name]}'
for f in PW FC ED CC OEM; do curl -s -A "$UA" "$R/$f?f=json" | jq -r '.services[]?|.name+":"+.type'; sleep 0.5; done
Q="$R/PW/SWQ_Permits/MapServer/0/query"
curl -s -A "$UA" "$Q?where=1%3D1&returnCountOnly=true&f=json"; echo
curl -s -A "$UA" "$Q?where=1%3D1&outFields=*&returnGeometry=false&resultRecordCount=5&orderByFields=ISSUED_DATE+DESC&f=json" | jq -c '.features[].attributes'
stat(){ curl -s -A "$UA" "$Q?where=1%3D1&groupByFieldsForStatistics=$1&outStatistics=%5B%7B%22statisticType%22%3A%22count%22%2C%22onStatisticField%22%3A%22OBJECTID%22%2C%22outStatisticFieldName%22%3A%22n%22%7D%5D&f=json" | jq -c '[.features[].attributes]'; }
stat CITY; stat PERMIT_STATUS
