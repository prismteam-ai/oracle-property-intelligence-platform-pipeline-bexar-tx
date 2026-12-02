"""Stage linked Fair Oaks Ranch permits as property_improvement records."""
import json, sys, datetime, collections
TYPE = {'IRR-RES': ('LandscapeIrrigation', 'New'), 'IRR-COM': ('LandscapeIrrigation', 'New'),
        'RMD-RES': ('GeneralBuilding', 'Alteration'), 'RMD-COM': ('CommercialConstruction', 'Alteration'),
        'FEN': ('Fencing', 'New'), 'BLD-NRES': ('ResidentialConstruction', 'New'), 'BLD-NCOM': ('CommercialConstruction', 'New'),
        'SWIM': ('PoolSpaInstallation', 'New'), 'ADD-RES': ('BuildingAddition', 'Addition'), 'ADD-COM': ('BuildingAddition', 'Addition'),
        'SOLAR': ('Solar', 'New'), 'DRIVEWAY': ('DrivewayPermit', None), 'ROW': ('RightOfWayPermit', None),
        'DEMO': ('Demolition', 'Remove'), 'MOVING': ('StructureMove', 'Other')}

def d(s):
    if not s or s.startswith('0/00'): return None
    x = datetime.datetime.strptime(s, '%m/%d/%Y').date()
    return x.isoformat() if datetime.date(1990, 1, 1) <= x <= datetime.date(2026, 11, 28) else 'BAD'

out, why = [], collections.Counter()
for r in json.load(open(sys.argv[1])):
    if not r.get('pid'): why[r['rule']] += 1; continue
    st = (r.get('status') or '').split()
    st = ' '.join(st[:2]) if st[:2] == ['Not', 'Started'] else (st[0] if st else '')
    if st.upper() == 'VOID': why['void'] += 1; continue
    if r['type_code'] not in TYPE: why['excluded_type:' + r['type_code']] += 1; continue
    status = 'Completed' if st.upper() == 'COMPLETE' else 'Permitted'
    dates = {k: d(r.get(k)) for k in ('applied', 'issued', 'completed')}
    if 'BAD' in dates.values(): why['invalid_date_quarantined'] += 1; continue
    if not dates['issued']: why['no_issue_date'] += 1; continue
    t, a = TYPE[r['type_code']]
    rec = {'source_http_request': {'method': 'GET', 'url': f"https://www.fairoaksranch.gov/ArchiveCenter/ViewFile/Item/{r['adid']}"},
           'request_identifier': f"fairoaksranch:{r['permit']}", 'permit_number': r['permit'],
           'improvement_type': t, 'improvement_action': a, 'improvement_status': status,
           'application_received_date': dates['applied'], 'permit_issue_date': dates['issued'],
           'completion_date': dates['completed'] if status == 'Completed' else None,
           'contractor_type': None, 'permit_required': True}
    out.append({'bcad_prop_id': r['pid'], 'rule': r['rule'], 'first_permit_property': not r['covered'],
                'source': 'City of Fair Oaks Ranch Building Codes Report (monthly PDF)', 'source_role': 'issuer',
                'raw_type': f"{r['type_code']} {r['type_name']}", 'raw_status': r.get('status'), 'unit_code': r.get('unit'),
                'property_improvement': rec})
assert len({o['property_improvement']['permit_number'] for o in out}) == len(out)
with open(sys.argv[2], 'w') as f:
    for o in out: f.write(json.dumps(o) + '\n')
print('staged', len(out), 'props', len({o['bcad_prop_id'] for o in out}),
      'first-permit props', len({o['bcad_prop_id'] for o in out if o['first_permit_property']}), dict(why))
