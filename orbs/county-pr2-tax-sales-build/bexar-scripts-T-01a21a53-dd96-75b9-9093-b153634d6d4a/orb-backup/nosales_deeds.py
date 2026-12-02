"""For #197 no-sales properties: does BCAD's own deed history list any deed, and do Clerk join rows link to them?"""
import gzip, json, collections
import duckdb
ns = {r[0]: r for r in duckdb.sql("select pid, bcad_type, property_type, property_usage_type from '/home/user/levers/nosales/nosales.parquet'").fetchall()}
X = '/home/user/incoming/clerk/x'
idx = {}
for l in gzip.open(f'{X}/bcad-index/bcad-deed-index.jsonl.gz', 'rt'):
    r = json.loads(l)
    if r['prop_id'] in ns:
        idx[r['prop_id']] = r
c = collections.Counter()
with_deeds = []
for pid in ns:
    r = idx.get(pid)
    if r is None:
        c['not_in_bcad_index (probe/new)'] += 1
    elif r.get('deeds'):
        c['bcad_lists_deeds'] += 1; with_deeds.append(pid)
    else:
        c['bcad_no_deeds'] += 1
print(dict(c))
linked = collections.Counter()
for l in gzip.open(f'{X}/clerk-join/rows.jsonl.gz', 'rt'):
    r = json.loads(l)
    for pid in (r.get('links') or {}):
        if pid in ns:
            linked[pid] += 1
print('no-sales properties with Clerk join links', len(linked), 'rows', sum(linked.values()))
ty = collections.Counter((ns[p][1], ns[p][3]) for p in with_deeds)
print('bcad_lists_deeds by type', ty.most_common(15))
smp = [ (p, idx[p]['deeds'][:2]) for p in with_deeds[:5]]
print(json.dumps(smp)[:2000])
json.dump({'counts': c, 'with_deeds': with_deeds, 'clerk_linked': linked}, open('/home/user/levers/nosales/deeds-check.json', 'w'))
