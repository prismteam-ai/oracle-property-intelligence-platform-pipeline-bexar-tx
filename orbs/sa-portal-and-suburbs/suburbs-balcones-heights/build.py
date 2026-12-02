import sys, json, csv, os, re, collections
rows_json, pkdir = sys.argv[1], sys.argv[2]
res = json.load(open(rows_json))
files = sorted(f for f in os.listdir(pkdir) if f.endswith('.pdf'))
by_file = collections.defaultdict(list)
for r in res: by_file[r['file']].append(r)
cols = ['permit_number', 'address', 'category', 'work_type', 'work_target', 'submitted', 'issued', 'cost', 'source_file', 'page']
out = []
index = []
for f in files:
    rec = json.load(open(os.path.join(pkdir, f + '.receipt.json')))
    pages = by_file.get(f, [])
    lists = collections.OrderedDict()
    last_m = None
    for p in pages:
        m = p['range_month']
        if not m and p['kind'] == 'cloudpermit':
            ms = collections.Counter('20%s-%02d' % (d.split('/')[2][-2:], int(d.split('/')[0])) for d in (r['submitted'] for r in p['rows']) if d)
            m = ms.most_common(1)[0][0] if ms else None
            if not m:
                y, mo = int(rec['meeting_date'][:4]), int(rec['meeting_date'][5:7]) - 1
                m = '%d-%02d' % ((y, mo) if mo else (y - 1, 12)) + ' (inferred from meeting date)'
        if not m and p['kind'] == 'iworq' and last_m and last_m[0] == 'iworq':
            m = last_m[1]
        last_m = (p['kind'], m)
        key = (p['kind'], m)
        L = lists.setdefault(key, {'vendor': 'iWorQ' if p['kind'] == 'iworq' else 'Cloudpermit', 'month_covered': m, 'pages': [], 'row_count': 0, 'parse_notes': set()})
        L['pages'].append(p['page']); L['row_count'] += len(p['rows'])
        if 'FALLBACK' in p['header']: L['parse_notes'].add('p%d: column parse failed; permit_number+submitted only' % p['page'])
        for r in p['rows']:
            out.append({**{k: r.get(k, '') for k in cols[:8]}, 'source_file': f, 'page': p['page']})
    lst = []
    for L in lists.values():
        L['parse_notes'] = sorted(L['parse_notes']); lst.append(L)
    index.append({'file': f, 'url': rec['url'], 'meeting_date': rec['meeting_date'], 'bytes': rec['bytes'],
                  'months_covered': [L['month_covered'] for L in lst], 'permit_lists': lst,
                  'permit_list_pages': [pg for L in lst for pg in L['pages']], 'row_count': sum(L['row_count'] for L in lst)})
with open(os.path.join(os.path.dirname(pkdir.rstrip('/')), 'permits.csv'), 'w', newline='') as fh:
    w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(out)
json.dump(index, open(os.path.join(pkdir, 'index.json'), 'w'), indent=1)
tot = sum(i['bytes'] for i in index)
print('files', len(index), 'rows', len(out), 'bytes', tot)
for i in index:
    print(i['meeting_date'], i['file'][19:50], i['permit_list_pages'], i['row_count'], [(L['vendor'], L['month_covered'], L['row_count']) for L in i['permit_lists']])
