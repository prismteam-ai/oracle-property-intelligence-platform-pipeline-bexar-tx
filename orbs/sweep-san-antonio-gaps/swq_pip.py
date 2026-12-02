"""SWQ permits are points with only an owner mailing address. Link only when the point falls in
one BCAD parcel AND the PROJECT_NAME is a street address matching that parcel's situs."""
import sys, glob, json, pickle, re, collections
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/sa')
from norm import norm_street, parse_situs
import duckdb
from shapely import STRtree, Polygon, points
A = '/home/user/sa/atlas'
D = pickle.load(open(f'{A}/index.pkl', 'rb')); pid, permitted = D['pid'], D['permitted']
situs = collections.defaultdict(set)
for u, pc in duckdb.sql(f"select unnormalized_address, property_cid from '{A}/c_address.parquet' where json_extract_string(source_http_request,'$.url') like 'https://maps.bexar.org/%'").fetchall():
    r = parse_situs(u)
    if r: situs[pc].add((r[0], r[1]))
geoms, gpc = [], []
for poly, pc in duckdb.sql(f"select polygon, property_cid from '{A}/c_geometry.parquet' where polygon is not null").fetchall():
    pts = [(p['longitude'], p['latitude']) for p in json.loads(poly)]
    if len(pts) >= 4:
        g = Polygon(pts); geoms.append(g if g.is_valid else g.buffer(0)); gpc.append(pc)
tree = STRtree(geoms)
U = 'https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query'
st, out = collections.Counter(), []
for page in sorted(glob.glob('/home/user/sa/raw/bexar_swq/page_*.json')):
    for f in json.load(open(page))['features']:
        a, g = f['attributes'], f.get('geometry')
        if a['PERMIT_STATUS'] not in ('Permit Issued', 'Completed') or not g:
            st['not_issued_or_no_point'] += 1; continue
        hits = {gpc[i] for i in tree.query(points(g['x'], g['y']), predicate='intersects')}
        if len(hits) != 1: st['parcel_not_unique'] += 1; continue
        pc = next(iter(hits))
        m = re.match(r'^\s*(\d+)\s+([A-Za-z][A-Za-z0-9 .]+?)\s*(\(|$)', a['PROJECT_NAME'] or '')
        if not m: st['no_site_address'] += 1; continue
        num, s = m.group(1), norm_street(m.group(2))
        if not any(n == num and (x == s or x.startswith(s + ' ')) for n, x in situs.get(pc, ())):
            st['situs_disagrees'] += 1; continue
        st['linked'] += 1
        out.append({'permit_number': a['PERMIT_NUMBER'], 'permit_status': a['PERMIT_STATUS'], 'issued_date_ms': a['ISSUED_DATE'],
            'project_name': a['PROJECT_NAME'], 'plat_id': a['PLAT_ID'], 'permit_type': 'Bexar County Stormwater Quality (construction) permit',
            'property_cid': pc, 'parcel_identifier': pid.get(pc), 'first_permit_property': pc not in permitted,
            'link_rule': 'point-in-parcel agreeing with site address in PROJECT_NAME',
            'source_http_request': {'method': 'GET', 'url': U, 'params': {'where': f"OBJECTID={a['OBJECTID']}", 'outFields': '*', 'outSR': '4326', 'f': 'json'}},
            'request_identifier': str(a['OBJECTID']), 'raw_page': page.rsplit('/', 1)[1]})
open('/home/user/sa/stage/bexar_swq_permits_linked.jsonl', 'w').writelines(json.dumps(o) + '\n' for o in out)
print(dict(st), 'props', len({o['property_cid'] for o in out}), 'FP', len({o['property_cid'] for o in out if o['first_permit_property']}))
for o in out[:20]: print(o['permit_number'], o['project_name'][:45], o['parcel_identifier'], sorted(situs[o['property_cid']])[:1], o['first_permit_property'])
