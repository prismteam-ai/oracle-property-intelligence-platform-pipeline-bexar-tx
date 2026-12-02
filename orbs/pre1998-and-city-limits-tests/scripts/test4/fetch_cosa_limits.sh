#!/bin/bash
# Download COSA city-limits polygon (public ArcGIS layer COSABoundary/FeatureServer/1) as GeoJSON in EPSG:4326.
mkdir -p /home/user/bexar/t4 && cd /home/user/bexar/t4
B=https://services.arcgis.com/g1fRTDLeMgspWrYp/ArcGIS/rest/services/COSABoundary/FeatureServer/1
curl -sS -o COSABoundary.geojson "$B/query?where=1%3D1&outFields=*&outSR=4326&f=geojson"
