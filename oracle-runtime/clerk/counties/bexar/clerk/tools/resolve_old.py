import json,re,sys,time
sys.path.insert(0,'/tmp/bexar-transform-clerk/scripts'); import hgo
W='/tmp/bexar-transform-clerk/work'
rows=json.load(open(f'{W}/all_rows.json'))
CO=re.compile(r'\b(LLC|INC|LP|LTD|TRUST|BANK|CORP|COMPANY|CO|HOMES|CITY|COUNTY|STATE|ESTATE|EST|ASSN|ASSOCIATION|PARTNERS|JOINT|VENTURE|FEDERAL|NATIONAL|SECRETARY|HOUSING|DEVELOPMENT)\b')
old=[r for r in rows.values() if r['docType']=='DEED' and r.get('bookVolumePage','--/--/--')!='--/--/--' and 1985<=r['year']<=2000]
cands=[]
for r in old:
  g=[p['name'] for p in r.get('parties',[]) if p.get('type')=='grantee' and p.get('name')]
  if len(g)==1 and not CO.search(g[0]) and len(g[0].split())>=3: cands.append((r,g[0]))
print('old rows',len(old),'person-grantee cands',len(cands))
found=[];calls=0
for r,g in cands[:30]:
  try: url,hits=hgo.search(' '.join(g.split()[:3])); calls+=1
  except Exception as e: print('err',e); continue
  pids=[]; 
  for h in hits:
    if h['Property ID'] not in pids and g.split()[0] in h['Owner Name'].upper(): pids.append(h['Property ID'])
  for pid in pids[:3]:
    u,st,b=hgo.deed_history(pid); calls+=1
    dh=json.loads(b) if st==200 and b else []
    m=[d for d in dh if (d.get('deed_book_id') or '').strip().lstrip('0')==r['volume'].lstrip('0') and (d.get('deed_book_page') or '').strip().lstrip('0')==r['page'].lstrip('0')]
    if m:
      open(f'{W}/dh_{pid}.json','wb').write(b); found.append({'docId':str(r['docId']),'instrument':r['docNumber'],'vp':r['bookVolumePage'],'prop_id':pid,'match':m[0]}); print('LINKED',r['docNumber'],r['bookVolumePage'],r['recordedDate'],pid,json.dumps(m[0]),flush=True); break
  if len(found)>=2: break
  time.sleep(0.2)
print('calls',calls); json.dump(found,open(f'{W}/resolve_old.json','w'),indent=1)
