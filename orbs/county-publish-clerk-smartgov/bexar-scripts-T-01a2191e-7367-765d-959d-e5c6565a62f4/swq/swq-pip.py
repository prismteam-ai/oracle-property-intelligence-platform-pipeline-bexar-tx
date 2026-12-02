# Point-in-parcel lookup on maps.bexar.org Parcels, 1 worker, spaced. Usage: swq-pip.py cand.json pip.jsonl
import json,sys,time,urllib.request,urllib.parse,os
U='https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query'
done=set()
if os.path.exists(sys.argv[2]): done={json.loads(l)['objectid'] for l in open(sys.argv[2])}
out=open(sys.argv[2],'a')
for r in json.load(open(sys.argv[1])):
  if r['objectid'] in done: continue
  q=dict(f='json',geometry=json.dumps({'x':r['lon'],'y':r['lat'],'spatialReference':{'wkid':4326}}),geometryType='esriGeometryPoint',inSR='4326',spatialRel='esriSpatialRelIntersects',outFields='PropID,Situs,State_cd,PropUse,LglDesc,Acres,ImprVal,YrBlt,IS_UDI,Owner',returnGeometry='false')
  req=urllib.request.Request(U+'?'+urllib.parse.urlencode(q),headers={'User-Agent':'Mozilla/5.0'})
  try:
    with urllib.request.urlopen(req,timeout=20) as h: code=h.status; d=json.load(h)
  except urllib.error.HTTPError as e:
    print('STOP http',e.code,r['objectid']); sys.exit(1)
  if 'error' in d: print('ERR',d['error']); sys.exit(1)
  out.write(json.dumps({'objectid':r['objectid'],'parcels':[f['attributes'] for f in d['features']]})+'\n'); out.flush()
  time.sleep(1.5)
print('done')
