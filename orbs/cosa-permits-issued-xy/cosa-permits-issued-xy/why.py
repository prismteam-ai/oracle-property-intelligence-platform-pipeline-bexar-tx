import json,gzip,collections,glob,re,sys
sys.path.insert(0,'cosa-run/lib'); import addr_norm
import pyarrow.parquet as pq
situs=collections.defaultdict(list)
for l in gzip.open('cosa-share/county7_situs.tsv.gz','rt'):
  k,z,p,_=l.rstrip('\n').split('\t'); situs[p].append(k)
pts={}
for f in ('pts.jsonl','pts_holdout.jsonl'):
  for l in open('cosa-run/'+f): r=json.loads(l); pts[(r['x'],r['y'])]=r
ag=collections.defaultdict(list)
for f in glob.glob('agol/pages/*.json'):
  for x in json.load(open(f))['features']: ag[(x['attributes']['Permit_Number'] or '').strip()].append(x['attributes'])
t=pq.read_table('cosa-share/pi236_permit_parcel.parquet').to_pylist()
hs=sorted({r['permit_number'] for r in t if r['source_host']=='aca-prod.accela.com' and r['permit_number'] in ag})
import random; random.Random(3).shuffle(hs); k=0
for n in hs:
  pp={(a['X_COORD'],a['Y_COORD']) for a in ag[n]}
  h=[{q['PropID'] for q in pts[p]['parcels']} for p in pp]
  if len(h)==1 and len(h[0])==1:
    pid=next(iter(h[0])); a={x['Address'].split(',')[0] for x in ag[n]}
    if not any(addr_norm.norm(x)==addr_norm.norm(s) for x in a for s in situs[pid]):
      print(n,a,'|',situs[pid]); k+=1
  if k>=12: break
# unlinked buildsa-address disagreements
