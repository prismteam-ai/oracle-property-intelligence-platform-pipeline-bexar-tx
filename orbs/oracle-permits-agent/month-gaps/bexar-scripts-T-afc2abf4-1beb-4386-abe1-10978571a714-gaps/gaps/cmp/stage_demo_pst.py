"""Stage COSA Demo_Permits linked by the city's PropID (DemolitionLocations layer 1) + address agreement, and
TCEQ UST installs (data.texas.gov jx8f-z4hu) linked by unique situs, as property_improvement candidates."""
import json, datetime, duckdb, jsonschema, collections
con = duckdb.connect('/tmp/bexar/bx.duckdb', read_only=True)
fl = {p: bool(a or b) for p, a, b in con.sql("select pid,in202,inp5 from props").fetchall()}
sch = json.load(open('/tmp/bexar/pi_class.json')); sch = sch.get('schema', sch)
V = jsonschema.Draft7Validator(sch)
def d(s):
    try: return datetime.datetime.strptime(s.split()[0], '%m/%d/%Y').date().isoformat()
    except Exception: return None
def q(url, oid, off):
    return {'method': 'GET', 'url': url, 'multiValueQueryString': {'f': ['json'], 'orderByFields': [oid], 'outFields': ['*'],
            'resultOffset': [str(off)], 'resultRecordCount': ['2000'], 'returnGeometry': ['false'], 'where': ['1=1']}}
out = {'demo': [], 'pst': []}
J = 'https://services.arcgis.com/g1fRTDLeMgspWrYp/arcgis/rest/services/DemolitionLocations/FeatureServer/1/query'
for r in json.load(open('/tmp/gaps/cosa/demo_propid_ok.json')):
    iss, app = d(r['ISSDTTM']), d(r['APDTTM'])
    if iss and iss[:4] in ('4014', '2105', '2207', '5201'): iss = None
    pi = {'source_http_request': q('https://services.arcgis.com/g1fRTDLeMgspWrYp/arcgis/rest/services/Demo_Permits/FeatureServer/0/query', 'FID', 0),
          'request_identifier': r['APNO'], 'permit_number': r['APNO'], 'improvement_type': 'Demolition', 'improvement_action': 'Remove',
          'improvement_status': None, 'application_received_date': app, 'permit_issue_date': iss, 'completion_date': None,
          'contractor_type': None, 'permit_required': True}
    out['demo'].append({'bcad_prop_id': r['bpid'], 'rule': 'city_propid+situs_number_street_agree', 'first_permit_property': not fl[r['bpid']],
        'source': 'City of San Antonio DSD Demo_Permits (ArcGIS Online); link from DemolitionLocations/1 PropID', 'source_role': 'issuer',
        'link_evidence': {'url': J, 'PropID': r['PropID'], 'layer_situs': r['Situs'], 'bcad_situs': r['baddr']},
        'placeholder_date_suspect': r['ISSDTTM'].strip() == '2/3/2003', 'property_improvement': pi})
for r in json.load(open('/tmp/gaps/pst/links.json')):
    pi = {'source_http_request': {'method': 'GET', 'url': 'https://data.texas.gov/resource/jx8f-z4hu.csv',
                                  'multiValueQueryString': {'facility_county': ['BEXAR'], 'pst_facility_number': [r['fac']]}},
          'request_identifier': f"tceq-pst-dc:{r['fac']}-{r['tank']}", 'permit_number': None, 'improvement_type': 'GasInstallation',
          'improvement_action': 'New', 'improvement_status': 'Completed', 'application_received_date': None, 'permit_issue_date': None,
          'completion_date': r['install'], 'contractor_type': None, 'permit_required': True}
    out['pst'].append({'bcad_prop_id': r['pid'], 'rule': 'pst_' + r['rule'], 'first_permit_property': r['first'],
        'source': 'TCEQ Petroleum Storage Tank delivery certificates (data.texas.gov jx8f-z4hu)', 'source_role': 'state_secondary',
        'link_evidence': {'facility': r['fac'], 'tank': r['tank'], 'name': r['name'], 'facility_address': f"{r['addr']}, {r['city']} {r['zip']}",
                          'bcad_situs': r['bcad'], 'ust_status': r['status']}, 'property_improvement': pi})
for k, rows in out.items():
    bad = sum(1 for x in rows if list(V.iter_errors(x['property_improvement'])))
    ids = collections.Counter(x['property_improvement']['request_identifier'] for x in rows)
    with open(f'/tmp/gaps/stage_{k}.jsonl', 'w') as f:
        for x in rows: f.write(json.dumps(x) + '\n')
    print(k, len(rows), 'invalid', bad, 'dup ids', sum(v > 1 for v in ids.values()), 'props', len({x['bcad_prop_id'] for x in rows}),
          'first', len({x['bcad_prop_id'] for x in rows if x['first_permit_property']}))
