#!/usr/bin/env python3
"""Stage Bexar County Fire Marshal occupancy records whose notes record a permit, CO,
final inspection or plan review, linked to exactly one BCAD property.

Usage: stage_fm.py <stage_dir> <county_propids.txt> <p214_propids.txt>
Raw pages + receipts go to <stage_dir>/raw; records to <stage_dir>/fm_permit_events.jsonl.
Requests are sequential (1 worker per host)."""
import hashlib, json, os, re, sys, time, urllib.parse, urllib.request, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fm_classify import POS, NEG  # noqa: E402  (classification rules)

STAGE, COUNTY_IDS, P214_IDS = sys.argv[1:4]
RAW = os.path.join(STAGE, 'raw'); os.makedirs(RAW, exist_ok=True)
FM = 'https://services1.arcgis.com/8onVmslF2KXErTHT/arcgis/rest/services/Bexar_Unincorporated_Businesses_FM/FeatureServer/2/query'
PAT = 'https://maps.bexar.org/arcgis/rest/services/PW/BxCoOpenGov/MapServer/0/query'
PARCELS = 'https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query'
receipts = open(os.path.join(STAGE, 'receipts.jsonl'), 'a')

def fetch(url, params, name):
    full = url + '?' + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            req = urllib.request.Request(full, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=60) as r:
                body, status = r.read(), r.status
            break
        except Exception as e:  # back off on errors / rate limits
            if attempt == 3: raise
            time.sleep(5 * (attempt + 1))
    path = os.path.join(RAW, name)
    open(path, 'wb').write(body)
    receipts.write(json.dumps({'file': os.path.relpath(path, STAGE), 'url': full,
        'fetched_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'status': status, 'sha256': hashlib.sha256(body).hexdigest(), 'bytes': len(body)}) + '\n')
    time.sleep(0.5)
    return json.loads(body)

def shr(url, params):
    return json.dumps({'method': 'GET', 'url': url,
                       'multiValueQueryString': {k: [str(v)] for k, v in params.items()}}, separators=(',', ':'))

TYPES = {'RD': 'RD', 'ROAD': 'RD', 'DR': 'DR', 'DRIVE': 'DR', 'ST': 'ST', 'STREET': 'ST', 'LN': 'LN', 'LANE': 'LN',
         'HWY': 'HWY', 'HIGHWAY': 'HWY', 'BLVD': 'BLVD', 'PKWY': 'PKWY', 'PARKWAY': 'PKWY', 'PKY': 'PKWY', 'AVE': 'AVE', 'CIR': 'CIR', 'CT': 'CT', 'TRL': 'TRL',
         'LOOP': 'LOOP', 'WAY': 'WAY', 'PASS': 'PASS', 'FWY': 'FWY', 'PL': 'PL', 'BND': 'BND', 'XING': 'XING'}

def norm_street(s):
    s = re.sub(r'[^A-Z0-9 ]', ' ', (s or '').upper())
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def parse_addr(a):
    num = a.get('NumberMilepost')
    name = norm_street(a.get('StreetOrHighwayName'))
    typ = TYPES.get(norm_street(a.get('StreetType')), norm_street(a.get('StreetType')))
    pre = norm_street(a.get('StreetPrefixDirection'))
    if not num or not name:
        m = re.match(r'\s*(\d+)\s+(.+?)\s*(#.*)?$', a.get('Address1') or '')
        if not m: return None
        num, rest = int(m.group(1)), norm_street(m.group(2)).split()
        if rest and rest[-1] in TYPES: typ, rest = TYPES[rest[-1]], rest[:-1]
        name = ' '.join(rest)
    return {'num': int(num), 'pre': pre, 'name': name, 'type': typ}

# 1. FM occupancy pages
records = []
for off in (0, 2000):
    p = {'where': '1=1', 'outFields': '*', 'orderByFields': 'ObjectID', 'resultOffset': off,
         'resultRecordCount': 2000, 'returnGeometry': 'false', 'f': 'json'}
    d = fetch(FM, p, f'fm_occupancies_offset{off}.json')
    for f in d['features']:
        records.append((f['attributes'], p))

county = set(open(COUNTY_IDS).read().split())
p214 = set(open(P214_IDS).read().split())
out = open(os.path.join(STAGE, 'fm_permit_events.jsonl'), 'w')
stats = {'events': 0, 'linked': 0, 'first_permit': 0, 'unlinked_reasons': {}}
first_props = set(); linked_props = set()
for a, page_params in records:
    note = (a.get('OccupancyNotes') or '').strip()
    kinds = sorted({k for k, rx in POS if rx.search(note)}) if note else []
    if not kinds: continue
    if kinds == ['building_permit'] and NEG.search(note) and not re.search(r'issued|renewed|extended|paid', note, re.I):
        continue
    if re.search(r'\bno permits? (were |was )?issued\b', note, re.I):  # stop-work notes, not permits
        continue
    stats['events'] += 1
    addr = parse_addr(a)
    link = {'method': None, 'prop_id': None}
    if addr:
        # exact normalized address against the PW parcel-address table
        name_rx = addr['name'].split()
        if name_rx and name_rx[-1] in TYPES:  # street type written into the name field
            addr['type'] = TYPES[name_rx[-1]]; addr['name'] = ' '.join(name_rx[:-1])
        raw_name = re.sub(r'\s+', ' ', (a.get('StreetOrHighwayName') or '').upper()).strip()
        names = {addr['name'], raw_name.replace("'", "")} - {''}
        w = f"HOUSE_NUMB='{addr['num']}' AND UPPER(Street_Nam) IN (" + ','.join("'" + n.replace("'", "''") + "'" for n in sorted(names)) + ")"
        q = {'where': w, 'outFields': 'PropID,HOUSE_NUMB,PreDir,Street_Nam,Street_Typ,Address', 'returnGeometry': 'false', 'f': 'json'}
        d = fetch(PAT, q, f"pat_oid{a['ObjectID']}.json")
        cands = {str(f['attributes']['PropID']) for f in d.get('features', [])
                 if not addr['type'] or norm_street(f['attributes'].get('Street_Typ')) in ('', addr['type'])}
        cands.discard('None')
        if len(cands) == 1:
            link = {'method': 'unique_exact_address', 'prop_id': cands.pop(), 'match_request': shr(PAT, q)}
        elif a.get('Longitude') and a.get('Latitude'):
            g = {'geometry': f"{a['Longitude']},{a['Latitude']}", 'geometryType': 'esriGeometryPoint', 'inSR': 4326,
                 'spatialRel': 'esriSpatialRelIntersects', 'outFields': 'PropID,Situs', 'returnGeometry': 'false', 'f': 'json'}
            d2 = fetch(PARCELS, g, f"pip_oid{a['ObjectID']}.json")
            hits = [f['attributes'] for f in d2.get('features', [])]
            ok = [h for h in hits if re.match(rf"\s*{addr['num']}\b", h.get('Situs') or '') and addr['name'].split()[0] in (h.get('Situs') or '').upper()]
            if len(ok) == 1 and (not cands or str(int(ok[0]['PropID'])) in cands):
                link = {'method': 'point_in_parcel_agrees_with_address', 'prop_id': str(int(ok[0]['PropID'])), 'match_request': shr(PARCELS, g),
                        'parcel_situs': ok[0].get('Situs')}
            else:
                link['reason'] = f'address candidates={len(cands)}, point-in-parcel agreeing={len(ok)}'
        else:
            link['reason'] = f'address candidates={len(cands)}, no point'
    else:
        link['reason'] = 'address not parseable'
    pid = link['prop_id']
    in_county = pid in county if pid else False
    first = bool(pid and in_county and pid not in p214)
    if pid and in_county:
        stats['linked'] += 1; linked_props.add(pid)
        if first: stats['first_permit'] += 1; first_props.add(pid)
    else:
        r = link.get('reason') or 'prop not in County table'
        stats['unlinked_reasons'][r.split(',')[0]] = stats['unlinked_reasons'].get(r.split(',')[0], 0) + 1
    oid_params = {'where': f"ObjectID={a['ObjectID']}", 'outFields': '*', 'returnGeometry': 'false', 'f': 'json'}
    rec = {
        'source': 'Bexar County Fire Marshal - Unincorporated Businesses (FM_Occupancies_UBC)',
        'source_http_request': shr(FM, oid_params),
        'request_identifier': f"BCFMO-OCC-{a['ObjectID']}",
        'raw_page_request': shr(FM, page_params),
        'fm_occupancy_id': a.get('UserOccupancyID'),
        'event_kinds': kinds,
        'permit_numbers': sorted(set(re.findall(r'\b(?:BLD|FPR|FMO|SYS)[-\s]?\d{4,}\b|\b\d{2}\.\d{3}BLD\b', note))),
        'note_dates': re.findall(r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b', note),
        'occupancy_notes': note,
        'business_name': a.get('Name'), 'occupancy_type': a.get('OccupancyType'), 'subcategory': a.get('Subcategory'),
        'address1': a.get('Address1'), 'city': a.get('City'), 'zip': a.get('Zip'),
        'year_built': a.get('YearBuilt'), 'latitude': a.get('Latitude'), 'longitude': a.get('Longitude'),
        'record_created_utc': a.get('CreationDate'),
        'link': link, 'prop_id_in_county_table': in_county, 'first_permit_property': first,
    }
    out.write(json.dumps(rec) + '\n')
stats['linked_properties'] = len(linked_props); stats['first_permit_properties'] = len(first_props)
json.dump(stats, open(os.path.join(STAGE, 'summary.json'), 'w'), indent=1)
print(json.dumps(stats, indent=1))
