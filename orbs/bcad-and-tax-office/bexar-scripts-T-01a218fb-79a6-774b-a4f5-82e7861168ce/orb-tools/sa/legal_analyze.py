import json, re, sys, collections, random
sys.path.insert(0, '/home/user/workspace/.amp/in/orb-backup/sa')
from legal_norm import norm
W = '/home/user/bexar-bcad/sa-work/'
L = W + 'legal/'

# BCAD index: normalized legal -> set of PIDs (captures)
idx = collections.defaultdict(set); n_bcad = n_norm = 0
for l in open(L + 'bcad_legal.jsonl'):
    p, s = json.loads(l); n_bcad += 1
    k = norm(s) if s and s != '__ERR__' else None
    if k: idx[k].add(p); n_norm += 1

def portal_legal(o):
    t = re.sub(r'^.*Notices/Parcel Details\s*', '', o.get('legal', ''))
    t = re.sub(r'\s*Legal Desc\s*$', '', t).strip().lstrip('"').strip()
    return t

p202 = set(x.strip() for x in open(W.replace('sa-work/', '') + 'gap/permit_pids_202.txt'))
staged = set()
for fn in ['gap/stage/first-permit-prop-ids.txt', 'gap/retired/primary/first-permit-prop-ids.txt',
           'sa-work/alias/stage/first-permit-prop-ids.txt', 'sa-work/geo/stage/first-permit-prop-ids.txt']:
    try: staged |= set(x.strip() for x in open('/home/user/bexar-bcad/' + fn))
    except FileNotFoundError: print('missing', fn)

hold = {}
for l in open(L + 'sample_holdout.jsonl'):
    r = json.loads(l); hold[r['ap']] = r['pid']

st = {s: collections.Counter() for s in ['sample_unmatched', 'sample_holdout']}
links = []; fp_props = set(); review = []
for l in open(L + 'raw.jsonl'):
    r = json.loads(l); s = r['set']; c = st[s]; c['done'] += 1
    if r.get('err'): c['err:' + r['err'][:12]] += 1; continue
    legs = [portal_legal(o) for o in r.get('out', [])]
    legs = [x for x in legs if x]
    if not r.get('out'): c['no_parcel'] += 1; continue
    if not legs: c['parcel_no_legal'] += 1; continue
    c['has_legal'] += 1
    keys = {norm(x) for x in legs}
    if None in keys or len(keys) != 1: c['not_single_whole_lot'] += 1; continue
    k = keys.pop(); pids = idx.get(k, set())
    if not pids: c['no_bcad_key'] += 1; continue
    if len(pids) > 1: c['bcad_ambiguous'] += 1; continue
    pid = next(iter(pids)); c['linked'] += 1
    if s == 'sample_holdout':
        c['hold_same' if hold.get(r['ap']) == pid else 'hold_diff'] += 1
        if hold.get(r['ap']) != pid: review.append(('HOLD_DIFF', r['ap'], legs, pid, hold.get(r['ap'])))
    else:
        fp = pid not in p202 and pid not in staged
        c['first_permit' if fp else 'already_permitted'] += 1
        if fp: fp_props.add(pid)
        links.append({'ap': r['ap'], 'pid': pid, 'key': k, 'legal': legs[0], 'first_permit': fp,
                      'addr': r.get('rowtext', '')[:120]})
json.dump(links, open(L + 'sample_links.json', 'w'), indent=1)
print('bcad captures', n_bcad, 'normalized whole-lot', n_norm, 'keys', len(idx),
      'unique keys', sum(1 for v in idx.values() if len(v) == 1))
for s, c in st.items(): print(s, dict(c))
print('first-permit distinct props', len(fp_props))
for x in review: print(x)
