"""Link TWDB wells/plugs and Bexar SWQ permits to BCAD parcels (#197 geometry) and
count linked properties that have no property_improvement in #199."""
import json, glob, collections
import duckdb, shapely
from shapely import STRtree, Polygon, points

D = '/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged'
L = '/home/user/levers'
c = duckdb.connect()

# #199 parcels with improvements: property_has_property_improvement keys on property_cid;
# its parcel table maps property_cid -> parcel_identifier.
p199 = set(r[0] for r in c.sql(f"select parcel_identifier from '{L}/p199/parcel.parquet'").fetchall())

rows = c.sql(f"select request_identifier, polygon from '{D}/geometry/*.parquet' where polygon is not null").fetchall()
ids, polys = [], []
for rid, pj in rows:
    pts = [(p['longitude'], p['latitude']) for p in json.loads(pj)]
    if len(pts) < 3:
        continue
    g = Polygon(pts)
    if not g.is_valid:
        g = g.buffer(0)
    ids.append(rid); polys.append(g)
tree = STRtree(polys)
print('parcels', len(polys), '#199 parcels', len(p199))


def link(name, recs, lon, lat, cat=None):
    xs, keep = [], []
    for r in recs:
        try:
            x, y = float(r[lon]), float(r[lat])
        except (TypeError, ValueError):
            continue
        if x > 0:
            x = -x
        xs.append((x, y)); keep.append(r)
    pt = points(xs)
    hit = tree.query(pt, predicate='within')  # [point_idx, poly_idx]
    by = collections.defaultdict(set)
    for pi, gi in zip(*hit):
        by[pi].add(ids[gi])
    groups = collections.defaultdict(list)
    for i, r in enumerate(keep):
        groups[cat(r) if cat else 'all'].append(i)
    groups['ALL'] = list(range(len(keep)))
    out = {}
    for g, idx in sorted(groups.items()):
        props = set()
        linked = 0
        for i in idx:
            if by.get(i):
                linked += 1
                props |= by[i]
        out[g] = dict(records=len(idx), linked=linked, properties=len(props),
                      not_in_199=len(props - p199))
    print(name, json.dumps(out, indent=1))
    return out


wells = json.load(open(f'{L}/twdb/bexar-wells.json', encoding='utf-8'))
plugs = json.load(open(f'{L}/twdb/bexar-plugs.json', encoding='utf-8'))
swq = []
for f in sorted(glob.glob(f'{L}/swq/p*.json')):
    for ft in json.load(open(f))['features']:
        a = ft['attributes']; g = ft.get('geometry') or {}
        a['x'] = g.get('x'); a['y'] = g.get('y'); swq.append(a)

EXCL = {'Environmental Soil Boring', 'Monitor'}
res = {
    'twdb_wells': link('wells', wells, 'CoordDDLong', 'CoordDDLat',
                       lambda r: 'soil/monitor' if r['ProposedUse'].strip() in EXCL else 'water_well'),
    'twdb_plugs': link('plugs', plugs, 'CoordDDLong', 'CoordDDLat'),
    'swq_permits': link('swq', swq, 'x', 'y'),
}
json.dump(res, open(f'{L}/link-results.json', 'w'), indent=1)
