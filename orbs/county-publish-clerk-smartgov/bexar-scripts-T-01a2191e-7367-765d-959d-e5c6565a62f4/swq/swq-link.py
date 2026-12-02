# Link selected SWQ permits to one BCAD parcel. Usage: venv/python -I swq-link.py cand.json pip.jsonl baseline202-dir out-dir
import json,sys,re,collections,datetime,zoneinfo,csv,duckdb
cand={r['objectid']:r for r in json.load(open(sys.argv[1]))}
pip={}
for l in open(sys.argv[2]): d=json.loads(l); pip[d['objectid']]=d['parcels']
base,out=sys.argv[3],sys.argv[4]
have={r[0] for r in duckdb.connect().execute(f"select parcel_identifier from '{base}/pi/parcel.0.parquet'").fetchall()}
CT=zoneinfo.ZoneInfo('America/Chicago')
BAD=re.compile(r'COMMON|GREEN ?BELT|OPEN SPACE|DRAINAGE|DRAIN ESMT|\bREM\b|REMAINDER|\bROW\b|RIGHT.OF.WAY|AMENITY|PARK\b|DETENTION|LANDSCAPE|\bHOA\b|ASSOC',re.I)
OK=('A','C1','E','F1','M','O')
cnt=collections.Counter();rows=[]
for oid,r in cand.items():
  ps=pip.get(oid)
  if ps is None: cnt['no_lookup']+=1; continue
  if len(ps)!=1: cnt['parcels_%s'%('0' if not ps else '2+')]+=1; continue
  p=ps[0];sc=(p['State_cd'] or '').strip();lg=p['LglDesc'] or ''
  if BAD.search(lg) or BAD.search(p['Owner'] or '') and not sc.startswith('A'): cnt['common_or_remainder']+=1; continue
  if not sc.startswith(OK): cnt['class_'+(sc or 'blank')]+=1; continue
  pid=str(int(p['PropID']))
  iss=datetime.datetime.fromtimestamp(r['issued_ms']/1000,CT).date().isoformat() if r['issued_ms'] else ''
  rows.append(dict(permit_number=r['permit_number'],status=r['status'],issued_date=iss,bcad_prop_id=pid,lon=r['lon'],lat=r['lat'],state_cd=sc,situs=(p['Situs'] or '').replace('\r\n',', ').strip(),legal=lg.strip(),project_name=r['project_name'],kind=r['kind'],in_202=pid in have,objectid=oid))
  cnt['kept']+=1
with open(f'{out}/swq-links.csv','w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
props=collections.defaultdict(list)
for x in rows: props[x['bcad_prop_id']].append(x)
first={k for k in props if k not in have}
stat=dict(cnt,unique_props=len(props),first_permit_props=len(first),first_permit_links=sum(len(props[k]) for k in first),by_class=collections.Counter(x['state_cd'][:2] for x in rows),by_kind=collections.Counter(x['kind'] for x in rows),first_by_class=collections.Counter(props[k][0]['state_cd'][:2] for k in first),no_date=sum(1 for x in rows if not x['issued_date']))
json.dump(stat,open(f'{out}/stats.json','w'),indent=1,default=dict);print(json.dumps(stat,indent=1,default=dict))
