import json,urllib.request,urllib.parse,time,duckdb,sys
B='https://maps.bexar.org/arcgis/rest/services/PW/BxCoOpenGov/MapServer/0/query'
ids=set();off=0
while True:
    q=urllib.parse.urlencode({'where':"PropID>'1400000' AND PropID<'1999999'",'outFields':'PropID','returnGeometry':'false','orderByFields':'OBJECTID','resultOffset':off,'resultRecordCount':1000,'f':'json'})
    d=json.load(urllib.request.urlopen(B+'?'+q,timeout=60));fs=d.get('features',[])
    ids|={f['attributes']['PropID'] for f in fs}
    if len(fs)<1000: break
    off+=1000;time.sleep(1)
c=duckdb.connect('/tmp/bexar/bx.duckdb',read_only=True)
have={r[0] for r in c.sql("select pid::varchar from props").fetchall()}
s7=[i for i in ids if len(i)==7 and i.isdigit()]
miss=[i for i in s7 if i not in have]
print('distinct 7-digit >=1400000',len(s7),'missing from props',len(miss),'missing >1471907',sum(int(i)>1471907 for i in miss))
