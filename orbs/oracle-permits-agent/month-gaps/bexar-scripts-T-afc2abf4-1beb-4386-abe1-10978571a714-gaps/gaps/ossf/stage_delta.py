"""Stage Bexar County OSSF (GovPilot) septic permits linked to BCAD prop_ids."""
import json, sys, datetime, collections

NODATE = len(sys.argv) > 3
links = json.load(open('/tmp/gaps/ossf/links_delta.json'))
raw = {r['Reference No']: r for r in json.load(open('/tmp/gaps/ossf/l308_20261202.json'))['data']}
PLACEHOLDER = ('14806 VALENCIA CIR', '2011 SANDY BND')
STATUS = {'Completed': 'Completed', 'Renewal Completed': 'Completed', 'Updated by Repair': 'Completed', 'Approved': 'Permitted'}
ACTION = {'New Construction': 'New', 'Repair': 'Repair', 'Emergency Repair': 'Repair', 'Emergency Repair and Renew': 'Repair',
          'Temporary Holding Tank': 'Other', '': None}

def d(s):
    if not s: return None
    return datetime.datetime.strptime(s.split()[0], '%m/%d/%Y').date().isoformat()

out, why = [], collections.Counter()
for l in links:
    r = raw[l['ref']]
    if not l['pid']: why[l['rule']] += 1; continue
    real_geo = l['fadd'] and not any(p in l['fadd'] for p in PLACEHOLDER)
    if real_geo and not l['agree']: why['geocode_disagrees'] += 1; continue
    if r['Application Type'] in ('Renew',): why['renewal_only'] += 1; continue
    if r['Status'] not in STATUS: why['not_issued:' + r['Status']] += 1; continue
    if not r['Application Date'] and not r['Decision Date'] and not NODATE: why['no_date'] += 1; continue
    if l['covered']: why['already_covered_property'] += 1
    rec = {
        'source_http_request': {'method': 'GET', 'url': 'https://map.govpilot.com/api/v1/datalayer/308/data', 'retrieved_at': '2026-12-02'},
        'request_identifier': 'bexar-ossf:' + l['ref'],
        'permit_number': l['ref'],
        'improvement_type': 'Plumbing',
        'improvement_action': ACTION.get(r['Application Type']),
        'improvement_status': STATUS[r['Status']],
        'application_received_date': d(r['Application Date']),
        'permit_issue_date': d(r['Decision Date']),
        'completion_date': None,
        'contractor_type': None,
        'permit_required': True,
    }
    out.append({'bcad_prop_id': l['pid'], 'rule': 'ossf_' + l['rule'] + ('+geocode_agree' if real_geo else ''),
                'first_permit_property': not l['covered'], 'source': 'Bexar County Environmental Services OSSF (GovPilot public map)',
                'source_role': 'issuer', 'property_improvement': rec})
seen = collections.Counter(o['property_improvement']['permit_number'] for o in out)
assert max(seen.values()) == 1
with open(sys.argv[2], 'w') as f:
    for o in out: f.write(json.dumps(o) + '\n')
print('staged', len(out), 'first-permit props', len({o['bcad_prop_id'] for o in out if o['first_permit_property']}), dict(why))
