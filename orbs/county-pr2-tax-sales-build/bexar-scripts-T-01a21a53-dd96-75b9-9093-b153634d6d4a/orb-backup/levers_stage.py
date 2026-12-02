"""Stage only the candidate levers: TWDB water wells (no soil borings/monitor) and
Bexar SWQ stormwater permits, each with its linked BCAD parcel and a not_in_199 flag."""
import json, glob, os
import duckdb
from shapely import STRtree, Polygon, points

D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
L = '/home/user/levers'
S = f'{L}/staged'
os.makedirs(S, exist_ok=True)
c = duckdb.connect()
p199 = set(r[0] for r in c.sql(f"select parcel_identifier from '{L}/p199/parcel.parquet'").fetchall())
ids, polys = [], []
for rid, pj in c.sql(f"select request_identifier, polygon from '{D}/geometry/*.parquet' where polygon is not null").fetchall():
    pts = [(p['longitude'], p['latitude']) for p in json.loads(pj)]
    if len(pts) < 3:
        continue
    g = Polygon(pts)
    ids.append(rid); polys.append(g if g.is_valid else g.buffer(0))
tree = STRtree(polys)


def stage(name, recs, lon, lat):
    xy = []
    for r in recs:
        try:
            x, y = float(r[lon]), float(r[lat])
        except (TypeError, ValueError):
            x = y = float('nan')
        xy.append((-abs(x), y))
    hit = tree.query(points(xy), predicate='within')
    by = {}
    for pi, gi in zip(*hit):
        by.setdefault(int(pi), []).append(ids[gi])
    props = set()
    with open(f'{S}/{name}.jsonl', 'w') as f:
        for i, r in enumerate(recs):
            parcels = sorted(by.get(i, []))
            props |= set(parcels)
            f.write(json.dumps({'parcels': parcels, 'not_in_199': [p for p in parcels if p not in p199], 'record': r}) + '\n')
    return dict(records=len(recs), linked=len(by), properties=len(props), not_in_199=len(props - p199))


wells = [r for r in json.load(open(f'{L}/twdb/bexar-wells.json', encoding='utf-8'))
         if r['ProposedUse'].strip() not in {'Environmental Soil Boring', 'Monitor'}]
swq = []
for fn in sorted(glob.glob(f'{L}/swq/p*.json')):
    for ft in json.load(open(fn))['features']:
        a = ft['attributes']; g = ft.get('geometry') or {}
        a['x'], a['y'] = g.get('x'), g.get('y'); swq.append(a)
summary = {
    'twdb_water_wells': stage('twdb-water-wells', wells, 'CoordDDLong', 'CoordDDLat'),
    'bexar_swq_permits': stage('bexar-swq-permits', swq, 'x', 'y'),
    'excluded': ['TWDB Environmental Soil Boring and Monitor wells', 'TWDB plugging reports'],
    'status': 'staged only; pending Utku decision on whether these count as permits',
}
json.dump(summary, open(f'{S}/SUMMARY.json', 'w'), indent=1)
print(json.dumps(summary, indent=1))
