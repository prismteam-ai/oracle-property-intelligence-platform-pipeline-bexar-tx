"""Relink unmatched SA legacy permits by point-in-parcel agreeing with the address.

For each unmatched row (number, street, zip):
  1. Find Bexar County address points with the same house number and normalized street name.
     Prefer points in the permit's zip; require that all matching points fall in one BCAD parcel.
  2. That parcel's property must have a BCAD situs on the same normalized street
     (class A: same number too -> address agrees exactly except zip;
      class B: number differs -> parcel carries one situs for several address points).
Only one property may result. Raw address-point pages carry receipts in raw/bexar_ap.
"""
import sys, glob, json, csv, gzip, pickle, collections
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/sa')
from norm import norm_street, parse_situs
import duckdb
from shapely import STRtree, Polygon, points

A = '/home/user/sa/atlas'
D = pickle.load(open(f'{A}/index.pkl', 'rb'))
pid, permitted = D['pid'], D['permitted']

# BCAD situs per property: set of (num, street) and streets
situs = collections.defaultdict(set)
for u, pc in duckdb.sql(f"select unnormalized_address, property_cid from '{A}/c_address.parquet' where json_extract_string(source_http_request, '$.url') like 'https://maps.bexar.org/%'").fetchall():
    r = parse_situs(u)
    if r:
        situs[pc].add((r[0], r[1]))

# Parcel polygons
geoms, gpc = [], []
for poly, pc in duckdb.sql(f"select polygon, property_cid from '{A}/c_geometry.parquet' where polygon is not null").fetchall():
    try:
        pts = [(p['longitude'], p['latitude']) for p in json.loads(poly)]
        if len(pts) >= 4:
            g = Polygon(pts)
            if not g.is_valid:
                g = g.buffer(0)
            geoms.append(g); gpc.append(pc)
    except Exception:
        pass
tree = STRtree(geoms)
print('polygons', len(geoms))

# Address points: (num, street_norm) -> list of (x, y, zip, address, fid, page)
aps = collections.defaultdict(list)
for page in sorted(glob.glob('/home/user/sa/raw/bexar_ap/page_*.json')):
    for f in json.load(open(page)).get('features', []):
        a = f['attributes']; g = f.get('geometry')
        if not g or not a.get('HOUSE_NUMB'):
            continue
        st = norm_street(' '.join(x for x in (a.get('PreDir'), a.get('Street_Nam'), a.get('Street_Typ'), a.get('PostDir')) if x))
        aps[(str(a['HOUSE_NUMB']), st)].append((g['x'], g['y'], str(a.get('ZIPCode') or ''), a.get('Address'), a['FID'], page.rsplit('/', 1)[1]))
print('address point keys', len(aps))

rows = [r for r in csv.DictReader(gzip.open('/home/user/sa/builder/sa-legacy-unlinked.csv.gz', 'rt')) if r['reason'] == 'unmatched']
cache, stats, out = {}, collections.Counter(), []
for r in rows:
    num = r['street_number'].strip(); st = norm_street(r['street_name_norm']); z = r['zip'][:5]
    key = (num, st, z)
    if key not in cache:
        res = None
        cand = aps.get((num, st), [])
        inz = [c for c in cand if c[2] == z]
        use = inz or cand
        if not use:
            res = ('no_address_point',)
        else:
            hits = set()
            for c in use:
                for i in tree.query(points(c[0], c[1]), predicate='intersects'):
                    hits.add(gpc[i])
            if len(hits) != 1:
                res = ('parcel_not_unique' if hits else 'no_parcel',)
            else:
                pc = next(iter(hits)); s = situs.get(pc, set())
                if (num, st) in s:
                    res = ('A', pc, use)
                elif any(x[1] == st for x in s):
                    res = ('B', pc, use)
                else:
                    res = ('situs_disagrees',)
        cache[key] = res
    res = cache[key]
    stats[res[0]] += 1
    if res[0] in ('A', 'B'):
        pc, use = res[1], res[2]
        c = use[0]
        out.append({
            'permit_number': r['permit_number'], 'source_xlsx': r['source_xlsx'],
            'legacy_street_key_raw': r['street_key_raw'], 'legacy_address': f'{num} {st} {z}',
            'property_cid': pc, 'parcel_identifier': pid.get(pc), 'first_permit_property': pc not in permitted,
            'link_class': res[0],
            'link_rule': 'point-in-parcel; parcel situs has same number and street (zip differs)' if res[0] == 'A'
                         else 'point-in-parcel; parcel situs on same street, different number (one situs for several address points)',
            'address_point': {'address': c[3], 'zip': c[2], 'fid': c[4], 'x': c[0], 'y': c[1], 'n_points': len(use),
                              'source_http_request': {'method': 'GET', 'url': 'https://services7.arcgis.com/uFAr0LUPy14bDaLg/arcgis/rest/services/BexarCountyAPs041626/FeatureServer/0/query',
                                                      'params': {'where': f'FID={c[4]}', 'outFields': '*', 'outSR': '4326', 'f': 'json'}},
                              'request_identifier': str(c[4]), 'raw_page': c[5]},
        })
for cls in ('A', 'B'):
    sel = [o for o in out if o['link_class'] == cls]
    with open(f'/home/user/sa/stage/sa_legacy_pip_relinks_class{cls}.jsonl', 'w') as f:
        for o in sel:
            f.write(json.dumps(o) + '\n')
    print(cls, 'rows', len(sel), 'properties', len({o['property_cid'] for o in sel}),
          'first-permit properties', len({o['property_cid'] for o in sel if o['first_permit_property']}))
print(dict(stats))
