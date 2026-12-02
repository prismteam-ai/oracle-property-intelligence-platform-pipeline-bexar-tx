"""Inventory source codes across prepared sample ZIPs. Usage: code_inventory.py <prepared-dir>"""
import json, os, sys, zipfile, collections
C = collections.defaultdict(collections.Counter)
for f in sorted(os.listdir(sys.argv[1])):
    if not f.endswith('.zip'): continue
    rid = f[:-4]
    d = json.loads(zipfile.ZipFile(os.path.join(sys.argv[1], f)).read(rid + '.json'))
    for k, v in d.items():
        r = v['response']
        if k.startswith('detail_'):
            C['propertyType'][r['PropertyTypeCode']['Code']] += 1
            C['use'][f"{r['Values']['PropertyUseCode'] and r['Values']['PropertyUseCode']['Code']}|{r['Values']['PropertyUseCode'] and r['Values']['PropertyUseCode']['Description']}"] += 1
            C['roll'][r['Values']['RollCode']] += 1
            C['subdv'][(r['Values']['AbsSubdvCode'] or {}).get('Description')] += 1
            for e in r.get('Exemptions') or []: C['exempt'][e['ExemptionTypeCode'].strip()] += 1
            for t in (r.get('TaxingJurisdictions') or {}).get('Details') or []: C['entity'][f"{t['entity_cd'].strip()}|{t['entity_file_as_name']}"] += 1
            for im in r.get('Improvements') or []:
                C['imp'][f"{im['ImprvTypeCode'].strip()}|{im['ImprvStateCode']['Code']}|{im['ImprvDescription']}"] += 1
                for x in im['Details']: C['det'][f"{x['ImprvDetTypeCode']['Code']}|{x['ImprvDetTypeCode']['Description']}|{x['ImprvDetMethCode']['Code']}"] += 1
            for l in r.get('Land') or []: C['land'][f"{l['LandTypeCode']['Code']}|{(l['StateCode'] or '').strip()}"] += 1
            if r.get('UdiOwners'): C['udi']['yes'] += 1
        if k == 'deeds':
            for x in r: C['deed'][f"{x['deed_type_cd'].strip()}|{x['deed_type_desc']}"] += 1; C['grantor']['null' if x['grantor'] is None else 'set'] += 1
for k, v in C.items():
    print('==', k); [print('  ', n, c) for c, n in sorted(((c, n) for n, c in v.items()), reverse=True)]
