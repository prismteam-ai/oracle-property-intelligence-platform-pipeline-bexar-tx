# Owner agreement between BCAD current owner and the TDHCA owner(s) on label-matched MH hits.
import json,re,collections
h=json.load(open('/tmp/bx/mh_hits.json'))
own={}
for l in open('/tmp/bx/mh_owner.jsonl'):
    r=json.loads(l); own[r['pid']]=r
STOP={'AND','JR','SR','II','III','EST','OF','THE','LLC','INC','ET','AL','UX','TRUST','TR','TRUSTEE','MRS','MR'}
def toks(s): return {t for t in re.sub(r'[^A-Z ]',' ',(s or '').upper()).split() if len(t)>2 and t not in STOP}
c=collections.Counter(); bad=[]
for p,v in h.items():
    o=own.get(p)
    if not o: c['not_fetched']+=1; continue
    if o['status']!=200: c[f"bcad_{o['status']}"]+=1; continue
    if o['conf']=='T': c['confidential']+=1; continue
    if o['type']!='MH': c['bcad_type_'+str(o['type'])]+=1
    bt=toks(o['owner']); recs=v['recs']
    last=max(recs,key=lambda r:(r['SaleDate'][-4:]+r['SaleDate'][:5]) if r['SaleDate'] else '')
    any_ok=any(bt & toks(r['OwnerName']) for r in recs)
    last_ok=bool(bt & toks(last['OwnerName']))
    c['owner_last_match' if last_ok else ('owner_some_match' if any_ok else 'owner_no_match')]+=1
    if not any_ok: bad.append((p,o['owner'],[r['OwnerName'] for r in recs][:2],[r['SaleDate'] for r in recs]))
print(c); print(bad[:12])
