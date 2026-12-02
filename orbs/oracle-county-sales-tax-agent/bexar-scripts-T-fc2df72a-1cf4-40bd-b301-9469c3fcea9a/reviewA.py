import json,random,time,urllib.request,sys
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
B="https://hgo.harrisgovern.com/bexar/api/property/property-details/"
def get(u):
    time.sleep(1.0)
    with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=30) as r:
        b=r.read(); return json.loads(b) if b else None
A=json.load(open('/tmp/bx/leverA.json'))
cand=[o for o in A if o['role']=='new_or_split_per_deed' and o['links'] not in (None,'null')]
bypid={}
for o in cand: bypid.setdefault(o['pid'],o)
random.seed(11); pick=random.sample(sorted(bypid),20)
res=[]
for pid in pick:
    o=bypid[pid]; other=list(json.loads(o['links']).keys())
    d=get(B+f"property-detail-data?PropertyId={pid}&Year=2026") or {}
    ow=d.get('Owner') or {}
    gr=[]
    for op in other[:2]:
        dh=get(B+f"property-deed-history?propertyId={op}") or []
        for x in dh:
            if (x.get('deed_num') or x.get('instrument_num') or '').strip()==o['inst'] or o['inst'] in json.dumps(x):
                gr.append((op,x.get('deed_dt'),x.get('grantor'),x.get('grantee'),x.get('deed_type_desc')))
    res.append(dict(pid=pid,inst=o['inst'],recorded=o['recorded'],ctx=o['ctx'],owner=('CONFIDENTIAL' if ow.get('ConfidentialFlag')=='T' else ow.get('FullName')),created=d.get('PropertyCreatedDate'),comment=(d.get('PropertyComment') or '')[:200],linked=other,matches=gr))
    print(json.dumps(res[-1]),flush=True)
json.dump(res,open('/tmp/bx/reviewA.json','w'))
