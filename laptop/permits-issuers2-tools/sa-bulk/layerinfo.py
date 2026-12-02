#!/usr/bin/env python3
"""usage: layerinfo.py <base_services_url> name1 name2 ... -> prints layers, counts, fields, date ranges. 2s gap."""
import sys, json, time, urllib.request, urllib.parse
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'}
def get(u):
    time.sleep(2); return json.load(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90))
base=sys.argv[1]
for n in sys.argv[2:]:
    su=f'{base}/{n}/FeatureServer' if '/' not in n else f'{base}/{n}'
    try: s=get(su+'?f=json')
    except Exception as e: print(n,'ERR',e); continue
    if 'error' in s: print(n,'ERR',s['error']); continue
    for L in s.get('layers',[])+s.get('tables',[]):
        lu=f"{su}/{L['id']}"
        try:
            m=get(lu+'?f=json'); c=get(lu+'/query?where=1%3D1&returnCountOnly=true&f=json').get('count')
        except Exception as e: print(lu,'ERR',e); continue
        flds=m.get('fields') or []
        dts=[f['name'] for f in flds if f['type']=='esriFieldTypeDate']
        rng={}
        for d in dts[:3]:
            try:
                st=json.dumps([{'statisticType':'min','onStatisticField':d,'outStatisticFieldName':'mn'},{'statisticType':'max','onStatisticField':d,'outStatisticFieldName':'mx'}])
                r=get(lu+'/query?where=1%3D1&outStatistics='+urllib.parse.quote(st)+'&f=json')
                a=r['features'][0]['attributes']; fm=lambda v: time.strftime('%Y-%m-%d',time.gmtime(v/1000)) if v else None
                rng[d]=(fm(a['mn']),fm(a['mx']))
            except Exception as e: rng[d]='ERR'
        print(json.dumps({'url':lu,'name':m.get('name'),'count':c,'maxRecordCount':m.get('maxRecordCount'),'editDate':(m.get('editingInfo') or {}).get('lastEditDate') and time.strftime('%Y-%m-%d',time.gmtime(m['editingInfo']['lastEditDate']/1000)),'fields':[f['name'] for f in flds],'dates':rng}))
        sys.stdout.flush()
