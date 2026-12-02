"""Fetch BCAD link evidence + seed for linked props, with receipts. usage: fetch_bcad.py <prop_id>..."""
import json,sys,hashlib,time,urllib.request,urllib.error,os
B='https://hgo.harrisgovern.com/bexar/api/property/property-details'
OUT='/tmp/bexar-transform-clerk/capture/bcad'; os.makedirs(OUT,exist_ok=True)
def get(path,params):
    q='&'.join(f'{k}={v}' for k,v in params.items()); url=f'{B}/{path}?{q}'
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'Accept':'application/json'}),timeout=40) as r: st,b=r.status,r.read()
    except urllib.error.HTTPError as e: st,b=e.code,b''
    return {'method':'GET','url':f'{B}/{path}','multiValueQueryString':{k:[str(v)] for k,v in params.items()},'status':st,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'captured_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())},b
receipts=json.load(open(f'{OUT}/receipts.json')) if os.path.exists(f'{OUT}/receipts.json') else {}
for pid in sys.argv[1:]:
    r={}
    for yr in (2026,2027):
        rec,b=get('property-detail-data',{'PropertyId':pid,'Year':yr})
        if rec['status']==200 and b: open(f'{OUT}/detail_{pid}.json','wb').write(b); r['detail']=rec; break
        r.setdefault('detail_misses',[]).append(rec)
    rec,b=get('property-deed-history',{'propertyId':pid}); open(f'{OUT}/deeds_{pid}.json','wb').write(b); r['deeds']=rec
    receipts[pid]=r; print(pid, r.get('detail',{}).get('status'), rec['status'], rec['bytes'], flush=True); time.sleep(0.2)
json.dump(receipts,open(f'{OUT}/receipts.json','w'),indent=1)
