"""Stage COSA Building Standards Board demolition orders (BSB_Orders) as CodeViolation records.
Link: the city's own PropID, accepted only when (a) PropID has a #197 County record, (b) the layer's
BCAD_Addre agrees with BCAD situs on number+street, and (c) the order's own Address has the same
house number and a street token sharing its first 3 letters with the situs street."""
import json, sys, collections, datetime, re
sys.path.insert(0, sys.argv[1])
import duckdb, addrmatch as M
con = duckdb.connect('/tmp/bexar/bx.duckdb', read_only=True)
P = {r[0]: r[1:] for r in con.sql("select pid,addr,in202,inp5 from props").fetchall()}
p5 = set(open('/home/user/workspace/repo/bexar-part5-first-permit-prop-ids.txt').read().split())
F = [f['attributes'] for f in json.load(open(sys.argv[2]))['features']]
URL = 'https://services.arcgis.com/g1fRTDLeMgspWrYp/ArcGIS/rest/services/BSB_Orders/FeatureServer/0/query'
out, why, seen = [], collections.Counter(), set()
for f in F:
    pid = str(f['PropID']) if f['PropID'] else None
    if not pid or pid not in P: why['no_county_record'] += 1; continue
    a, b = M.norm(f['BCAD_Addre'] or ''), M.norm(P[pid][0] or '')
    if not (a and b and a[:2] == b[:2]): why['layer_bcad_addr_disagrees'] += 1; continue
    t = (f['Address'] or '').upper().split()
    if not t or t[0].lstrip('0') != b[0] or not any(x[:3] == y[:3] for x in t[1:] for y in b[1].split() if len(x) >= 3):
        why['order_addr_disagrees'] += 1; continue
    key = str(f['ECCO__'])
    if key in seen: why['dup_case'] += 1; continue
    seen.add(key)
    rec = {'source_http_request': {'method': 'GET', 'url': URL, 'multiValueQueryString': {
               'where': [f"FID={f['FID']}"], 'outFields': ['*'], 'f': ['json']}},
           'request_identifier': f"cosa-bsb:{key}", 'permit_number': key,
           'improvement_type': 'CodeViolation', 'improvement_action': None, 'improvement_status': None,
           'completion_date': None, 'contractor_type': None}
    out.append({'bcad_prop_id': pid, 'rule': 'bsb_propid+bcad_addr_agree+order_addr_agree',
                'first_permit_property': not (P[pid][1] or P[pid][2] or pid in p5),
                'source': 'City of San Antonio Building Standards Board orders (COSA ArcGIS BSB_Orders)',
                'source_role': 'issuer', 'raw_order': f['Order_'], 'raw_status': f['Status_1'],
                'raw_fiscal_year': f['Fiscal_Yea'],
                'raw_hearing_date': datetime.datetime.utcfromtimestamp(f['Agenda_Dat'] / 1000).date().isoformat() if f['Agenda_Dat'] else None,
                'property_improvement': rec})
with open(sys.argv[3], 'w') as fo:
    for o in out: fo.write(json.dumps(o) + '\n')
print('staged', len(out), 'props', len({o['bcad_prop_id'] for o in out}),
      'first-permit', len({o['bcad_prop_id'] for o in out if o['first_permit_property']}), dict(why))
