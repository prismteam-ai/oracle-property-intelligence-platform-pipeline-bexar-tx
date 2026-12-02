"""Point-in-parcel fallback for renamed-street legacy rows that failed the exact zip match.

For each distinct (number, new street base) on an official rename: Bexar County address point
(HOUSE_NUMB + Street_Nam) -> exactly one point -> Bexar Parcels by point -> exactly one PropID
-> BCAD situs of that property must have the same number and the new street base.
Raw responses are saved with receipts.
"""
import sys, re, csv, gzip, json, pickle, hashlib, time, collections, urllib.parse, urllib.request, datetime
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/sa')
from norm import norm_street, strip_suffix, parse_situs
import duckdb

exec(open('/home/user/workspace/repo/.amp/in/orb-backup/sa/relink_renames.py').read().split('D = pickle.load')[0])  # PAIRS, matters, mdate
D = pickle.load(open('/home/user/sa/atlas/index.pkl', 'rb'))
idx, pid, permitted = D['idx'], D['pid'], D['permitted']
bcad_to_pc = {v: k for k, v in pid.items()}
A = '/home/user/sa/atlas'
situs_by_pc = collections.defaultdict(set)
for u, pc in duckdb.sql(f"select unnormalized_address, property_cid from '{A}/c_address.parquet' where json_extract_string(source_http_request, '$.url') like 'https://maps.bexar.org/%'").fetchall():
    r = parse_situs(u)
    if r:
        situs_by_pc[pc].add((r[0], strip_suffix(r[1])))

RAW = '/home/user/sa/raw/pip'; import os; os.makedirs(RAW, exist_ok=True)
receipts = open(f'{RAW}/receipts.jsonl', 'a')
def get(url, params, tag):
    q = url + '?' + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(q, timeout=60) as resp:
                body = resp.read(); status = resp.status
            break
        except Exception as e:
            time.sleep(2 ** attempt); body = None; status = str(e)
    h = hashlib.sha256(body or b'').hexdigest()
    path = f'{RAW}/{tag}.json'
    open(path, 'wb').write(body or b'')
    receipts.write(json.dumps({'url': q, 'utc': datetime.datetime.utcnow().isoformat() + 'Z', 'status': status, 'sha256': h, 'path': path}) + '\n')
    time.sleep(0.3)
    return json.loads(body) if body else {}, {'method': 'GET', 'url': url, 'params': params}

old_to = collections.defaultdict(list)
for mid, old, new in PAIRS:
    old_to[old].append((mid, new))
def file_date(src):
    m = re.search(r'issued_(\d\d)_(\d\d)_(\d{4})_(\d\d)_(\d\d)_(\d{4})', src)
    return f'{m.group(6)}-{m.group(4)}-{m.group(5)}' if m else None

linked_already = {json.loads(l)['permit_number'] for l in open('/home/user/sa/stage/sa_legacy_rename_relinks.jsonl')}
todo = collections.defaultdict(list)
for r in csv.DictReader(gzip.open('/home/user/sa/builder/sa-legacy-unlinked.csv.gz', 'rt')):
    if r['reason'] != 'unmatched' or r['permit_number'] in linked_already:
        continue
    st = norm_street(r['street_name_norm']); base = strip_suffix(st)
    t = st.split(' ')
    cand = old_to.get(base) or (old_to.get(' '.join(t[1:])) if t[0] in ('N', 'S', 'E', 'W') else None)
    if not cand:
        continue
    fd = file_date(r['source_xlsx'])
    for mid, new in cand:
        d = mdate(matters[mid])
        if fd and d and fd <= d:
            todo[(r['street_number'].strip(), strip_suffix(norm_street(new)) or new, mid, d)].append(r)
print('distinct addresses', len(todo))

AP = 'https://services7.arcgis.com/uFAr0LUPy14bDaLg/arcgis/rest/services/BexarCountyAPs041626/FeatureServer/0/query'
PAR = 'https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query'
out = open('/home/user/sa/stage/sa_legacy_rename_relinks.jsonl', 'a'); stats = collections.Counter()
for (num, newbase, mid, d), rows in todo.items():
    if not num.isdigit():
        stats['bad_number'] += 1; continue
    tag = f'ap_{num}_{newbase.replace(" ", "_")}'
    ap, apreq = get(AP, {'where': f"HOUSE_NUMB={num} AND Street_Nam='{newbase}'", 'outFields': 'Address,ZIPCode,AddrKey', 'outSR': '4326', 'f': 'json'}, tag)
    feats = ap.get('features', [])
    pts = {(round(f['geometry']['x'], 6), round(f['geometry']['y'], 6)) for f in feats if f.get('geometry')}
    if len(pts) != 1:
        stats['ap_not_unique' if pts else 'ap_none'] += 1; continue
    x, y = next(iter(pts))
    pr, preq = get(PAR, {'geometry': f'{x},{y}', 'geometryType': 'esriGeometryPoint', 'inSR': '4326', 'spatialRel': 'esriSpatialRelIntersects', 'outFields': 'PropID,Situs', 'returnGeometry': 'false', 'f': 'json'}, f'par_{num}_{newbase.replace(" ", "_")}')
    props = {str(f['attributes']['PropID']) for f in pr.get('features', [])}
    if len(props) != 1:
        stats['parcel_not_unique'] += 1; continue
    bcad = next(iter(props)); pc = bcad_to_pc.get(bcad)
    if not pc or (num, newbase) not in situs_by_pc.get(pc, set()):
        stats['situs_disagrees'] += 1; continue
    stats['addresses_linked'] += 1
    for r in rows:
        stats['rows_linked'] += 1
        out.write(json.dumps({
            'permit_number': r['permit_number'], 'source_xlsx': r['source_xlsx'],
            'legacy_street_key_raw': r['street_key_raw'], 'legacy_address': f"{num} {r['street_name_norm']} {r['zip']}",
            'relinked_address': feats[0]['attributes']['Address'], 'property_cid': pc, 'parcel_identifier': bcad,
            'first_permit_property': pc not in permitted,
            'link_rule': 'point-in-parcel agreeing with address after official street-name change',
            'link_evidence': {'address_point_request': apreq, 'parcel_request': preq, 'point': [x, y]},
            'rename_evidence': {'legistar_matter_id': mid, 'ordinance_date': d, 'title': matters[mid]['MatterTitle'][:300],
                                'source_http_request': {'method': 'GET', 'url': f'https://webapi.legistar.com/v1/sanantonio/matters/{mid}'},
                                'request_identifier': str(mid)},
        }) + '\n')
print(dict(stats))
