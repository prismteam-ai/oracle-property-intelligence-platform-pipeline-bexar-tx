# Accept Clerk legal-join hits only when name-corroborated; stage sales; print a fresh 20-row review of accepted rows.
import json,re,collections,random,datetime
J=json.load(open('/tmp/bx/clerk_join.json'));G=J['gap_hits']
own={}
for l in open('/tmp/bx/clerk_owner.jsonl'):
    r=json.loads(l); own[r['pid']]=r
STOP={'AND','JR','SR','II','III','EST','OF','THE','LLC','INC','ET','AL','UX','TRUST','TR','TRUSTEE','LP','LTD','TEXAS','HOMES','HOME','CO','COMPANY','SAN','ANTONIO','CITY','COUNTY','INVESTMENTS','INVESTMENT','PROPERTIES','PROPERTY','HOLDINGS','GROUP','REAL','ESTATE','BANK','CHURCH','PARTNERS','DEVELOPMENT','LAND','RANCH','ASSOCIATION','FUND','CAPITAL','MANAGEMENT','REVOCABLE','LIVING','FAMILY','NATIONAL','SERIES','USA','AMERICA','FIRST','HOUSING','AUTHORITY'}
NOSALE=re.compile(r'^(PUBLIC|THE PUBLIC)$')
def toks(s): return {t for t in re.sub(r'[^A-Z ]',' ',(s or '').upper()).split() if len(t)>2 and t not in STOP}
def dt(s):
    try: return datetime.datetime.strptime(s,'%m/%d/%Y')
    except Exception: return None
c=collections.Counter(); acc=[]; out=open('/home/user/workspace/repo/.amp/in/orb-backup/bexar/staged/sales_clerk_legal.jsonl','w')
for p,docs in G.items():
    r=own.get(p)
    if not r or r['status']!=200: c['no_bcad']+=1; continue
    if r['conf']=='T': c['confidential']+=1; continue
    bt=toks(r['owner'])
    ds=[(dn,d) for dn,d in docs.items() if not all(NOSALE.match((g or '').strip().upper()) or not g for g in d['grantee'])]
    if not ds: c['dedication_only']+=1; continue
    CUT=datetime.datetime(2025,1,1)
    need=min(2,len(bt)) or 99
    m=lambda names: any(len(bt&toks(g))>=need for g in names if g)
    ok=[(dn,d) for dn,d in ds if m(d['grantee']) or ((dt(d['rec']) or CUT)>=CUT and m(d['grantor']))]
    if not ok: c['no_name_link']+=1; continue
    c['accepted']+=1; c['deeds']+=len(ok); acc.append(p)
    for dn,d in ok:
        x=dt(d.get('inst') or '') or dt(d['rec'])
        out.write(json.dumps(dict(request_identifier=p,instrument_number=dn,ownership_transfer_date=x.date().isoformat() if x else None,recorded=d['rec'],grantee=[g for g in d['grantee'] if g],
            match='legal_'+d['via']+'_unique+name_corroborated',source_http_request=dict(method='GET',url='https://bexar.tx.publicsearch.us/results',note='offline join of captured results pages')))+'\n')
out.close()
print(c)
done=set(json.loads(l)['pid'] for l in open('/tmp/bx/clerk_owner.jsonl'))
random.seed(4242); pick=random.sample(acc,20)
OK={}
for l in open('/home/user/workspace/repo/.amp/in/orb-backup/bexar/staged/sales_clerk_legal.jsonl'):
    x=json.loads(l); OK.setdefault(x['request_identifier'],set()).add(x['instrument_number'])
for p in pick:
    d=random.choice(sorted((kv for kv in G[p].items() if kv[0] in OK[p]),key=lambda kv:kv[0]))
    print(p,'|',own[p]['owner'][:32],'|',d[0],d[1]['rec'],'|',d[1]['grantor'][:1],'->',d[1]['grantee'][:2],'|',d[1]['legal'][:90])
