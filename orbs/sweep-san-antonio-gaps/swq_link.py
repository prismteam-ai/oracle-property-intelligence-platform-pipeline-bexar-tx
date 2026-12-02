"""Link Bexar County SWQ (stormwater quality) permits to BCAD parcels when the permit polygon
lies essentially inside one parcel (>=90% of permit area in one parcel, and that parcel holds
>=50% of its own area inside the permit), i.e. a single-property site permit, not a subdivision."""
import glob, json, pickle, collections
import duckdb
from shapely import STRtree, Polygon
from shapely.geometry import shape

A = '/home/user/sa/atlas'
D = pickle.load(open(f'{A}/index.pkl', 'rb'))
pid, permitted = D['pid'], D['permitted']
geoms, gpc = [], []
for poly, pc in duckdb.sql(f"select polygon, property_cid from '{A}/c_geometry.parquet' where polygon is not null").fetchall():
    pts = [(p['longitude'], p['latitude']) for p in json.loads(poly)]
    if len(pts) >= 4:
        g = Polygon(pts)
        geoms.append(g if g.is_valid else g.buffer(0)); gpc.append(pc)
tree = STRtree(geoms)
U = 'https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query'
out, st = [], collections.Counter()
for page in sorted(glob.glob('/home/user/sa/raw/bexar_swq/page_*.json')):
    for f in json.load(open(page))['features']:
        a, g = f['attributes'], f.get('geometry')
        if a['PERMIT_STATUS'] in ('Canceled', 'Received', 'In Review') or not g or not g.get('rings'):
            st['skip_status_or_geom'] += 1; continue
        try:
            pg = shape({'type': 'Polygon', 'coordinates': g['rings']}).buffer(0)
        except Exception:
            st['bad_geom'] += 1; continue
        cands = [(i, geoms[i].intersection(pg).area) for i in tree.query(pg, predicate='intersects')]
        cands = [(i, ar) for i, ar in cands if ar > 0]
        if not cands:
            st['no_parcel'] += 1; continue
        i, ar = max(cands, key=lambda x: x[1])
        if ar < 0.9 * pg.area or ar < 0.5 * geoms[i].area:
            st['multi_parcel_site'] += 1; continue
        pc = gpc[i]; st['linked'] += 1
        out.append({'permit_number': a['PERMIT_NUMBER'], 'permit_status': a['PERMIT_STATUS'], 'issued_date_ms': a['ISSUED_DATE'],
                    'project_name': a['PROJECT_NAME'], 'plat_id': a['PLAT_ID'], 'city': a['CITY'], 'receiving_waters': a['RECEIVING_WATERS'],
                    'permit_type': 'Bexar County Stormwater Quality (construction) permit',
                    'property_cid': pc, 'parcel_identifier': pid.get(pc), 'first_permit_property': pc not in permitted,
                    'link_rule': 'permit polygon >=90% inside one BCAD parcel (single-site permit)',
                    'source_http_request': {'method': 'GET', 'url': U, 'params': {'where': f"OBJECTID={a['OBJECTID']}", 'outFields': '*', 'outSR': '4326', 'f': 'json'}},
                    'request_identifier': str(a['OBJECTID']), 'raw_page': page.rsplit('/', 1)[1]})
with open('/home/user/sa/stage/bexar_swq_permits_linked.jsonl', 'w') as fh:
    for o in out:
        fh.write(json.dumps(o) + '\n')
print(dict(st), 'properties', len({o['property_cid'] for o in out}), 'first-permit', len({o['property_cid'] for o in out if o['first_permit_property']}))
for o in out[:20]:
    print(o['permit_number'], o['issued_date_ms'], o['project_name'][:50], o['parcel_identifier'], o['first_permit_property'])
