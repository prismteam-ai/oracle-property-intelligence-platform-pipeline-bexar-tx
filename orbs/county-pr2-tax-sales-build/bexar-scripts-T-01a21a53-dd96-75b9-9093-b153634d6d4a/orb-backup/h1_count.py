import json, collections, pyarrow.parquet as pq
ids = set(map(str, pq.read_table('/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged/property/part-00000.parquet', columns=['parcel_identifier']).column(0).to_pylist()))
c = collections.Counter(); seen = set()
for l in open('/home/user/levers/review/owner-flags.jsonl'):
    r = json.loads(l); p = r['pid']
    if p not in ids: c['not_in_197'] += 1; continue
    seen.add(p)
    if 'err' in r: c['err'] += 1; continue
    conf = r.get('conf') == 'T'; web = r.get('web') not in (None, 'N')
    c['conf_T'] += conf; c['web_set'] += web; c['either'] += conf or web; c['both'] += conf and web
    if conf or web: c['either_with_name'] += r.get('name', False)
    c['web=' + str(r.get('web'))] += 1
print('197 properties', len(ids), 'matched', len(seen), 'missing scan', len(ids - seen)); print(dict(c))
