import sys,json,urllib.request,urllib.parse,time
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
def get(u):
    r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=60); return json.load(r)
for base in sys.argv[1:]:
    try:
        d=get(base+'?f=json'); time.sleep(2)
        c=get(base+'/query?where=1%3D1&returnCountOnly=true&f=json'); time.sleep(2)
        flds=[(f['name'],f['type'].replace('esriFieldType','')) for f in d.get('fields') or []]
        print('==',base,'|',d.get('name'),'| type',d.get('type'),'| count',c.get('count',c),'| maxRec',d.get('maxRecordCount'))
        print('  fields:',', '.join(f'{n}:{t}' for n,t in flds))
        dates=[n for n,t in flds if t=='Date']
        if dates:
            st=[{'statisticType':s,'onStatisticField':f,'outStatisticFieldName':f'{s}_{f}'[:30]} for f in dates for s in ('min','max')]
            q=urllib.parse.urlencode({'where':'1=1','outStatistics':json.dumps(st),'f':'json'})
            r=get(base+'/query?'+q); time.sleep(2)
            import datetime
            for k,v in (r.get('features') or [{}])[0].get('attributes',{}).items():
                print('  ',k, datetime.datetime.utcfromtimestamp(v/1000).date() if isinstance(v,(int,float)) else v)
            if 'error' in r: print('  stats err',r['error'].get('message'))
    except Exception as e: print('==',base,'ERR',e)
