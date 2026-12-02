import sys,json,collections,re,datetime
sys.path.insert(0,'/home/user/workspace/repo/.amp/in/orb-backup/bexar')
from grantee_index import target_key
import duckdb
STOP={'AND','JR','SR','II','III','EST','OF','THE','LLC','INC','ET','AL','UX','TRUST','TR','TRUSTEE','LP','LTD','TEXAS','HOMES','HOME','CO','COMPANY','SAN','ANTONIO','CITY','COUNTY','INVESTMENTS','INVESTMENT','PROPERTIES','PROPERTY','HOLDINGS','GROUP','REAL','ESTATE','BANK','CHURCH','PARTNERS','DEVELOPMENT','LAND','RANCH','ASSOCIATION','FUND','CAPITAL','MANAGEMENT','REVOCABLE','LIVING','FAMILY','NATIONAL','SERIES','USA','AMERICA','FIRST','HOUSING','AUTHORITY'}
def toks(s): return {t for t in re.sub(r'[^A-Z ]',' ',(s or '').upper()).split() if len(t)>2 and t not in STOP}
c=duckdb.connect('/tmp/bx/bx.duckdb',read_only=True)
t=set(open('/home/user/workspace/repo/.amp/in/orb-backup/bexar/newplat_targets.txt').read().split())
own={json.loads(l)['pid']:json.loads(l)['owner_full_name'] for l in open('/home/user/workspace/repo/.amp/in/orb-backup/bexar-gap__newplat_owners.jsonl')}
idx=collections.defaultdict(list)
for l in open('/tmp/bx/grantee_idx.jsonl'):
    r=json.loads(l); idx[r['sub']].append(r)
leg=dict(c.sql('select pid,legal from p').fetchall())
kc=collections.Counter(target_key(v) for v in leg.values())
lo=collections.defaultdict(set)
for dn,links in c.sql("select docNumber, cast(links as varchar) from clerk where links is not null").fetchall():
    for p in json.loads(links): lo[dn].add(p)
K=collections.Counter(); ex=[]
for p in t:
    k=target_key(leg.get(p))
    if not all(k): continue
    rows=[r for r in idx.get(k[0],[]) if r['blk']==k[1] and k[2] in r['lots']]
    if not rows: continue
    bt=toks(own.get(p)); need=min(2,len(bt))
    nm=[r for r in rows if need and any(len(bt&toks(g))>=need for g in r['grantee'])]
    if not nm: K['no_name_match']+=1; continue
    if kc[k]!=1: K['key_not_unique']+=1; continue
    other=[r for r in nm if lo.get(r['doc']) and p not in lo[r['doc']]]
    if len(other)==len(nm):
        K['deed_linked_to_other_pid']+=1
        if len(ex)<10: q=sorted(lo[other[0]['doc']])[0]; ex.append((p,leg[p][:75],'| other',q,(leg.get(q) or '')[:60]))
    else: K['would_hit']+=1
print(K)
for e in ex: print(e)
