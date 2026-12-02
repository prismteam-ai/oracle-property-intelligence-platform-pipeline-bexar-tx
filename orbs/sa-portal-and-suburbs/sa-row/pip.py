# Point-in-parcel for ROW permits: X_COORD/Y_COORD (lon/lat) inside exactly one BCAD parcel polygon.
# usage: python -I pip.py <permits.csv> <c_geom.parquet> <out.csv>
import sys, json, duckdb, pandas as pd
from shapely.geometry import Polygon, Point
from shapely.strtree import STRtree
src, geom, out = sys.argv[1:4]
k = pd.read_csv(src, dtype=str).fillna("")
x = pd.to_numeric(k.X_COORD, errors="coerce"); y = pd.to_numeric(k.Y_COORD, errors="coerce")
pad = 0.01
q = f"""select request_identifier, polygon from '{geom}' where polygon is not null"""
rows = duckdb.sql(q).fetchall()
ids, polys = [], []
x0, x1, y0, y1 = x.min() - pad, x.max() + pad, y.min() - pad, y.max() + pad
for pid, p in rows:
    pts = json.loads(p)
    if len(pts) < 3: continue
    lo, la = pts[0]["longitude"], pts[0]["latitude"]
    if not (x0 <= lo <= x1 and y0 <= la <= y1): continue
    try:
        g = Polygon([(v["longitude"], v["latitude"]) for v in pts])
        if not g.is_valid: g = g.buffer(0)
    except Exception: continue
    ids.append(pid); polys.append(g)
tree = STRtree(polys)
res = []
for i, (xx, yy) in enumerate(zip(x, y)):
    if pd.isna(xx) or pd.isna(yy): res.append(""); continue
    pt = Point(xx, yy)
    hits = sorted({ids[j] for j in tree.query(pt, predicate="within")}) if False else sorted({ids[j] for j in tree.query(pt) if polys[j].contains(pt)})
    res.append(";".join(hits))
k["pip_ids"] = res
k[["RECORD_ID", "pip_ids"]].to_csv(out, index=False)
n = k.pip_ids.str.len() > 0
print("polygons", len(polys), "points", len(k), "in_one", int((n & ~k.pip_ids.str.contains(";")).sum()), "in_many", int(k.pip_ids.str.contains(";").sum()), "none", int((~n).sum()))
