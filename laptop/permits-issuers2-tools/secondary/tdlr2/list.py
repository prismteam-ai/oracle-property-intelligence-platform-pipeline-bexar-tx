#!/usr/bin/env python3
"""TDLR TABS project search list capture (POST /TABS/Search/SearchProjects), per city in Bexar County.
usage: python3 -I list.py <out_dir> <cities.tsv name<TAB>id>  ; 2.5 s gap, stops on any non-200."""
import sys, os, json, time, urllib.request, urllib.parse, http.cookiejar, hashlib, datetime
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
out, lst = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def get(url, data=None):
    r=urllib.request.Request(url, data=data, headers={'User-Agent':UA,'Accept-Language':'en-US,en;q=0.9','X-Requested-With':'XMLHttpRequest'})
    with op.open(r, timeout=60) as resp: return resp.status, resp.read()
get('https://www.tdlr.texas.gov/TABS/Search'); time.sleep(2.5)
for line in open(lst):
    name, cid = line.rstrip('\n').split('\t')
    if cid in ('None',''): continue
    start=0; total=None
    while total is None or start < total:
        fn=os.path.join(out, f'{cid}_{start}.json')
        if os.path.exists(fn):
            d=json.load(open(fn)); total=d['recordsTotal']; start+=100; continue
        form={'draw':'1','start':str(start),'length':'100','order[0][column]':'3','order[0][dir]':'desc','LocationCounty':'2015','LocationCity':cid}
        for i,c in enumerate(['ProjectId','ProjectNumber','ProjectName','ProjectCreatedOn','ProjectStatus','FacilityName','City','County','TypeOfWork','EstimatedCost','DataVersionId']):
            form[f'columns[{i}][data]']=c
        body=urllib.parse.urlencode(form).encode(); t=time.time()
        st,b=get('https://www.tdlr.texas.gov/TABS/Search/SearchProjects', body)
        if st!=200: print('STOP',st); sys.exit(3)
        d=json.loads(b); total=d['recordsTotal']
        d['_receipt']={'source_http_request':{'method':'POST','url':'https://www.tdlr.texas.gov/TABS/Search/SearchProjects','body':form},'http_status':st,'sha256':hashlib.sha256(b).hexdigest(),'elapsed_s':round(time.time()-t,2),'captured_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
        json.dump(d, open(fn,'w')); print(name, cid, start, total, len(d['data']), round(time.time()-t,2), flush=True)
        start+=100; time.sleep(2.5)
