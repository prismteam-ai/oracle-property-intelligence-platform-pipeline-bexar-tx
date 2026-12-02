import json,collections,sys
exec(open('est.py').read().split('c=collections.Counter()')[0])
SUF=set(S.values())|set(S)
def bare(k):
    t=k.split()
    if len(t)>2 and t[-1] in SUF: t=t[:-1]
    return ' '.join(t)
bz=collections.defaultdict(set)
for (k,z),v in idx.items(): bz[(bare(k),z)]|=v
c=collections.Counter()
for l in open(f'{W}/unlinked.jsonl'):
    r=json.loads(l)
    if r['reason']!='unmatched': continue
    k=norm(r['key']); z=r.get('zip') or ''
    m=idx.get((k,z))
    if m and len(m)==1: c['suffix_fix']+=1; continue
    if not m and len(idx_nozip.get(k,()))==1: c['suffix_fix_nozip']+=1; continue
    m2=bz.get((bare(k),z))
    if m2 and len(m2)==1: c['bare_street+zip']+=1
    elif m2: c['bare_ambiguous']+=1
    else: c['still_unmatched']+=1
print(dict(c))
