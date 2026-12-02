import json,re,sys,time,hashlib
sys.path.insert(0,'/tmp/bexar-transform-clerk/scripts'); import hgo
W='/tmp/bexar-transform-clerk/work'
rows=json.load(open(f'{W}/all_rows.json')); picked=json.load(open(f'{W}/picked.json'))
out={}; calls=0
def norm(s): return re.sub(r'\s+',' ',(s or '').upper()).strip()
def strip0(s): return (s or '').strip().lstrip('0')
for cat,docid in picked.items():
  if not docid: continue
  r=rows[docid]; inst=r['docNumber']; res={'docId':docid,'instrument':inst,'candidates':[],'searches':[]}
  vp=r.get('bookVolumePage','--/--/--'); vol=r.get('volume'); pg=r.get('page')
  queries=[]
  if r.get('propAddress'):
    a=norm(r['propAddress'][0]['address1']); a=re.sub(r',?\s*#.*$','',a); queries.append(('address',' '.join(a.split()[:3])))
  for l in r.get('legals',[]):
    if l.get('developmentName'): queries.append(('legal',norm(l['developmentName'])))
    elif l.get('description') and (l.get('legalType') or '').lower()=='survey': queries.append(('legal',norm(l['description'])[:60]))
  cands=[]
  for kind,q in queries[:2]:
    try: url,hits=hgo.search(q); calls+=1
    except Exception as e: res['searches'].append({'q':q,'err':str(e)}); continue
    res['searches'].append({'kind':kind,'q':q,'hits':len(hits)})
    seen=set()
    for h in hits:
      pid=h['Property ID']; 
      if pid in seen: continue
      seen.add(pid); addr=norm(h['Property Address']); leg=norm(h['Legal Description'])
      score=0
      if kind=='address':
        num=q.split()[0]; street=q.split()[1] if len(q.split())>1 else ''
        if addr.startswith(num+' ') and street in addr: score=2
      else:
        lots=[x for l in r.get('legals',[]) for x in [l.get('lot')] if x]; blks=[x for l in r.get('legals',[]) for x in [l.get('block')] if x]
        if lots and any(re.search(rf'\bLOT {re.escape(strip0(x))}\b',leg) for x in lots): score+=1
        if blks and any(re.search(rf'\bBLK {re.escape(strip0(x))}\b',leg) for x in blks): score+=1
      if score>=2: cands.append((pid,h['Property Address'],h['Legal Description']))
    if cands: break
  for pid,addr,leg in cands[:5]:
    url,st,b=hgo.deed_history(pid); calls+=1
    dh=json.loads(b) if st==200 and b else []
    hit=[d for d in dh if (d.get('deed_num') or '').strip()==inst or (vol and pg and strip0(d.get('deed_book_id'))==strip0(vol) and strip0(d.get('deed_book_page'))==strip0(pg))]
    res['candidates'].append({'prop_id':pid,'addr':addr,'legal':leg,'deed_rows':len(dh),'match':[{k:(v.strip() if isinstance(v,str) else v) for k,v in d.items()} for d in hit]})
    open(f'{W}/dh_{pid}.json','wb').write(b); 
    if hit: break
    time.sleep(0.3)
  out[cat]=res
  m=[c for c in res['candidates'] if c['match']]
  print(cat, inst, r['recordedDate'], 'cands',len(res['candidates']), 'LINKED '+m[0]['prop_id'] if m else 'unlinked', json.dumps(m[0]['match'][0]) if m else '', flush=True)
json.dump(out,open(f'{W}/resolve.json','w'),indent=1); print('calls',calls)
