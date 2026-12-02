#!/usr/bin/env python3
"""First-permit estimator against Atlas #199. usage: first_permit.py <rows.csv> [--pid COL | --addr COL --zip COL]
Prints matched parcels, first-permit parcels (no permit in #199) and their split by jurisdiction. Run with ~/bexar-data/venv/bin/python -I."""
import sys, csv, json, glob, re, collections
sys.path.insert(0, '/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
import pyarrow.parquet as pq
A = '/Users/utkuozdil/bexar-data/atlas199/'; C = '/Users/utkuozdil/bexar-data/permits-issuers2/'
have = set(pq.read_table(A + 'pi199_parcel.parquet', columns=['parcel_identifier']).column(0).to_pylist())
allp = set(pq.read_table(A + 'county_parcel.parquet', columns=['parcel_identifier']).column(0).to_pylist())
juris = {}
for f in glob.glob(C + 'unincorporated-bexar/bexar-mat-nocosa/*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f)).get('features', []):
        a = ft['attributes']; pid = (a.get('PropID') or '').strip()
        if pid: juris[pid] = re.sub(r'^(CITY|TOWN) OF ', '', (a.get('City') or '').strip().upper()) or 'UNINCORPORATED'
a = sys.argv[1:]; opt = lambda k: a[a.index(k) + 1] if k in a else None
rows = list(csv.DictReader(open(a[0], newline='', errors='ignore')))
pids = set()
if opt('--pid'):
    for r in rows:
        p = str(r.get(opt('--pid')) or '').strip().split('.')[0]
        if p in allp: pids.add(p)
else:
    from match import load_situs, match
    idx = load_situs()
    for r in rows:
        m = match(idx, r.get(opt('--addr')) or '', (r.get(opt('--zip')) or '')[:5] or None)
        if m: pids.add(m[0][0])
first = {p for p in pids if p not in have}
print(json.dumps({'rows': len(rows), 'matched_parcels': len(pids), 'first_permit_parcels': len(first),
  'by_juris': dict(collections.Counter(juris.get(p, 'SAN ANTONIO') for p in first).most_common())}, indent=1))
