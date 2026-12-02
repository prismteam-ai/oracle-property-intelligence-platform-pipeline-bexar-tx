#!/usr/bin/env python3
"""Parcel index: BCAD prop_id -> County property_cid, polygon centroid, jurisdiction (County LocalJurisdictions
layer, point in polygon on the published parcel polygon's representative point), and whether the published
property_improvement group (Atlas #196) already gives the property a permit.

Usage: parcels.py <atlas_dir> <cities.geojson> <out.parquet>
"""
import json
import sys

import pyarrow as pa
import pyarrow.parquet as pq
from shapely.geometry import Polygon, shape
from shapely.strtree import STRtree

atlas, cities_p, out = sys.argv[1:4]
cities = json.load(open(cities_p))["features"]
cgeom = [shape(f["geometry"]) for f in cities]
cname = [f["properties"]["JURIS"].strip() for f in cities]
tree = STRtree(cgeom)

par = pq.read_table(f"{atlas}/c_parcel.parquet", columns=["parcel_identifier", "cid", "property_cid"]).to_pylist()
phg = {r["from_cid"]: r["to_cid"] for r in pq.read_table(f"{atlas}/c_parcel_has_geometry.parquet", columns=["from_cid", "to_cid"]).to_pylist()}
geo = {r["cid"]: r["polygon"] for r in pq.read_table(f"{atlas}/c_geometry.parquet", columns=["cid", "polygon"]).to_pylist()}
have = set(pq.read_table(f"{atlas}/pi_parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist())

rows = {"prop_id": [], "property_cid": [], "lat": [], "lon": [], "jurisdiction": [], "has_published_permit": [], "polygon": []}
for r in par:
    pid = r["parcel_identifier"]
    poly = None
    g = geo.get(phg.get(r["cid"]))
    if g:
        pts = json.loads(g)
        if pts and isinstance(pts[0], list):
            pts = pts[0]
        try:
            P = Polygon([(p["longitude"], p["latitude"]) for p in pts])
            if not P.is_valid:
                P = P.buffer(0)
            poly = P
        except Exception:
            poly = None
    j = None
    lat = lon = None
    if poly is not None and not poly.is_empty:
        c = poly.representative_point()
        lat, lon = c.y, c.x
        hits = [i for i in tree.query(c) if cgeom[i].contains(c)]
        j = cname[hits[0]] if hits else "Outside city layer"
    rows["prop_id"].append(pid)
    rows["property_cid"].append(r["property_cid"])
    rows["lat"].append(lat)
    rows["lon"].append(lon)
    rows["jurisdiction"].append(j or "no-geometry")
    rows["has_published_permit"].append(pid in have)
    rows["polygon"].append(poly.wkt if poly is not None and not poly.is_empty else None)
pq.write_table(pa.table(rows), out)
import collections
print(len(rows["prop_id"]), collections.Counter(rows["jurisdiction"]).most_common(40))
