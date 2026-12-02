# Auto-check every MH hit (TDHCA latest record vs #197 situs) and print a 20-row hand-review sheet with BCAD owner.
import json,re,random,sys,datetime,collections,os
hits=json.load(open('/tmp/bx/mh_hits.json'))
def d(s):
    try: return datetime.datetime.strptime(s,'%m/%d/%Y')
    except Exception: return None
def toks(s): return {t for t in re.sub(r'[^A-Z0-9 ]',' ',(s or '').upper()).split() if len(t)>1 and t not in ('TX','SAN','ANTONIO','AND','THE','DR','RD','ST','LN','AVE','BLVD','LOT','SPACE','SP','TRL')}
def num(s):
    m=re.match(r'\s*(\d+)',s or ''); return m.group(1) if m else None
stat=collections.Counter(); out={}
for pid,h in hits.items():
    recs=sorted(h['recs'],key=lambda r:(d(r['SaleDate']) or datetime.datetime.min, r['CertDate'] and d(r['CertDate']) or datetime.datetime.min))
    last=recs[-1]; sit=(h['situs'] or '').split(',')[0]
    addr_ok= bool(num(sit)) and num(sit)==num(last['Loc_Addr1']) and bool(toks(sit)&toks(last['Loc_Addr1']))
    stat['addr_match' if addr_ok else ('no_situs' if not num(sit) else 'addr_mismatch')]+=1
    sales=sorted({r['SaleDate'] for r in recs if d(r['SaleDate'])},key=d)
    out[pid]=dict(n_records=len(recs),sales=sales,last_sale=last['SaleDate'],last_owner=last['OwnerName'],loc=last['Loc_Addr1'],situs=sit,addr_ok=addr_ok,labels=h['labels'])
print(len(out),stat, 'sales rows',sum(len(v['sales']) for v in out.values()))
json.dump(out,open('/tmp/bx/mh_hits_eval.json','w'))
random.seed(5); pick=random.sample(sorted(out),min(20,len(out)))
open('/tmp/bx/mh_review_pids.txt','w').write('\n'.join(pick))
