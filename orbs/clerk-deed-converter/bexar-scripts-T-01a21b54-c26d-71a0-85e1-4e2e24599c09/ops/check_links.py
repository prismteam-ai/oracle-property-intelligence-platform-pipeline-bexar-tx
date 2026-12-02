import gzip, json, collections, sys
sys.path.insert(0, '/home/user/code/oracle-bexar-convert/bexar-convert/tracks/clerk/lib')
from join import t0
bcad = {}
for l in open('/home/user/work/bcad-index/bcad-deed-index.jsonl'):
    r = json.loads(l)
    bcad[r['prop_id']] = r.get('deeds') or []
def iso(mdy):
    try:
        m, d, y = mdy.split('/'); return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
    except Exception: return None
c = collections.Counter(); ex = collections.defaultdict(list); dup = collections.Counter()
rec_month = collections.Counter(); rec_month_l = collections.Counter()
for l in gzip.open('/home/user/work/clerk-join/rows.jsonl.gz', 'rt'):
    r = json.loads(l)
    m = iso(r['recorded'] or '')[:7] if iso(r['recorded'] or '') else 'none'
    rec_month[m] += 1
    if r.get('unlinked') == 'non-unique-doc-number': dup[len(r['docNumber'])] += 1
    if not r.get('links'): continue
    rec_month_l[m] += 1
    ci = iso(r['instrument_date'] or '')
    short = len(r['docNumber']) != 11
    for p, basis in r['links'].items():
        for d in bcad[p]:
            hit = (basis == 'instrument' and d['deed_num'] == r['docNumber']) or (basis == 'volume-page' and t0(d['deed_book_id']) == r['vol'] and t0(d['deed_book_page']) == r['pg'])
            if not hit: continue
            k = f"{basis}/{'short' if short else '11'}"
            if not d['date'] or not ci: c[k+'/nodate'] += 1
            elif d['date'] == ci: c[k+'/same'] += 1
            elif abs(int(d['date'][:4]) - int(ci[:4])) <= 1: c[k+'/near'] += 1
            else:
                c[k+'/far'] += 1
                if len(ex[k]) < 6: ex[k].append((p, r['docNumber'], r['vol'], r['pg'], ci, r['recorded'], d['date'], d['deed_num']))
            break
for k in sorted(c): print(k, c[k])
for k, v in ex.items(): print(k); [print('  ', x) for x in v]
print('dup by len', sorted(dup.items()))
print('link rate by month (last 8):')
for m in sorted(rec_month)[-8:]: print(' ', m, rec_month[m], rec_month_l[m], round(rec_month_l[m]/rec_month[m], 3))
