# Select lot/residence-level SWQ permits. Usage: swq-select.py all.json out.json
import json,re,sys,collections
F=json.load(open(sys.argv[1]))
EXC=re.compile(r'\blots\b|\d+\s*lots|amenity|parking lot|model home|home (bldg|building)|home depot|\bunit\b(?!.*\blot\s*\d)|lot\s*\w+\s*(&|and|,)\s*\w|\d\s*&\s*\d+\s+[a-z]|&\s*\d{3,}',re.I)
RES=re.compile(r'\bresidence\b|residential (home|construction)|\bhome\b|\bhouse\b',re.I)
LOT=re.compile(r'\blot\s*[-_#]?\s*[a-z]?\d+',re.I)
ADDR=re.compile(r'^\s*\d{2,6}\s+[A-Za-z]')
out=[];why=collections.Counter()
for f in F:
  a=f['attributes'];n=(a['PROJECT_NAME'] or '').replace('\r',' ').replace('\n',' ').strip()
  g=f.get('geometry')
  kind=None
  if RES.search(n): kind='residence'
  elif LOT.search(n): kind='lot'
  elif ADDR.match(n): kind='address'
  if not kind: continue
  if EXC.search(n): why['excluded_'+kind]+=1; continue
  if not g or g.get('x') in (None,'NaN'): why['nogeom']+=1; continue
  out.append(dict(permit_number=a['PERMIT_NUMBER'],status=a['PERMIT_STATUS'],issued_ms=a['ISSUED_DATE'],project_name=n,plat_id=a['PLAT_ID'],city=a['CITY'],kind=kind,objectid=a['OBJECTID'],lon=g['x'],lat=g['y']))
  why['kept_'+kind]+=1
json.dump(out,open(sys.argv[2],'w'),indent=0)
print(dict(why),len(out))
c=collections.Counter((round(r['lon'],5),round(r['lat'],5)) for r in out); print('dup points',[(k,v) for k,v in c.items() if v>1][:10])
