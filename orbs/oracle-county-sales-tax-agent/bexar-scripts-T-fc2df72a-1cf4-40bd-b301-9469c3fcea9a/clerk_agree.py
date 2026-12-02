# Grantee-vs-current-BCAD-owner agreement for Clerk legal-join gap hits (sample), and 20-row review sheet.
import json,re,collections,random,datetime
J=json.load(open('/tmp/bx/clerk_join.json'));G=J['gap_hits']
own={}
for l in open('/tmp/bx/clerk_owner.jsonl'):
    r=json.loads(l); own[r['pid']]=r
STOP={'AND','JR','SR','II','III','EST','OF','THE','LLC','INC','ET','AL','UX','TRUST','TR','TRUSTEE','LP','LTD','TEXAS','HOMES','HOME','CO','COMPANY'}
def toks(s): return {t for t in re.sub(r'[^A-Z ]',' ',(s or '').upper()).split() if len(t)>2 and t not in STOP}
def dt(s):
    try: return datetime.datetime.strptime(s,'%m/%d/%Y')
    except Exception: return datetime.datetime.min
c=collections.Counter(); rows=[]
for p,r in own.items():
    if r['status']!=200: c['bcad_'+str(r['status'])]+=1; continue
    if r['conf']=='T': c['confidential']+=1; continue
    docs=sorted(G[p].items(),key=lambda kv:dt(kv[1]['rec']))
    bt=toks(r['owner'])
    last=docs[-1][1]
    lastg=any(bt&toks(g) for g in last['grantee'] if g)
    anyg=any(bt&toks(g) for _,d in docs for g in d['grantee'] if g)
    anyp=any(bt&toks(g) for _,d in docs for g in d['grantee']+d['grantor'] if g)
    k='last_grantee=owner' if lastg else ('earlier_grantee=owner' if anyg else ('owner_is_grantor' if anyp else 'no_name_link'))
    c[k]+=1
    rows.append(dict(pid=p,k=k,owner=r['owner'],ndocs=len(docs),last_doc=docs[-1][0],last_rec=last['rec'],grantee=last['grantee'][:2],grantor=last['grantor'][:2],via=last['via'],legal=last['legal'][:110],comment=r['comment'][:90]))
print(len(rows),c)
json.dump(rows,open('/tmp/bx/clerk_agree_rows.json','w'))
random.seed(8); pick=random.sample(rows,20)
for x in pick: print(json.dumps(x))
for x in [r for r in rows if r['k']=='no_name_link'][:10]: print('NOLINK',json.dumps(x))
