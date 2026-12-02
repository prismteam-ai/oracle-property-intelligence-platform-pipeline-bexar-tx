import sys,json,urllib.request,urllib.parse,time,datetime
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
def get(u): return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=60))
L=sys.argv[1]; fields=sys.argv[2].split(','); where=sys.argv[3] if len(sys.argv)>3 else '1=1'
st=[{'statisticType':s,'onStatisticField':f,'outStatisticFieldName':(s+'_'+f)[:28]} for f in fields for s in ('min','max','count')]
r=get(L+'/query?'+urllib.parse.urlencode({'where':where,'outStatistics':json.dumps(st),'f':'json'}))
if 'error' in r: print('ERR',r['error']); sys.exit()
for k,v in r['features'][0]['attributes'].items():
    print(' ',k, datetime.datetime.utcfromtimestamp(v/1000).date() if isinstance(v,(int,float)) and v>1e11 else v)
