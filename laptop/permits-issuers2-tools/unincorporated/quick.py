import sys,json,urllib.request,time
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
def get(u):
    t=time.time(); d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=40)); return d, round(time.time()-t,1)
for L in sys.argv[1:]:
    try:
        d,t1=get(L+'?f=json'); time.sleep(2)
        c,t2=get(L+'/query?where=1%3D1&returnCountOnly=true&f=json'); time.sleep(2)
        print('==',L,'|',d.get('name'),'|',d.get('type'),'| count',c.get('count',c),'| maxRec',d.get('maxRecordCount'),f'| {t1}s/{t2}s')
        print('  fields:',', '.join(f"{f['name']}:{f['type'][13:]}" for f in d.get('fields') or []))
    except Exception as e: print('==',L,'ERR',e)
    sys.stdout.flush()
