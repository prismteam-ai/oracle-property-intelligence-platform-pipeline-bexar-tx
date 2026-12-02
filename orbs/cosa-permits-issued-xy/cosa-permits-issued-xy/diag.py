import json,gzip,collections,re,sys,glob
sys.path.insert(0,'cosa-run/lib'); import addr_norm
import pyarrow.parquet as pq
L=set(pq.read_table('cosa-share/county7_legal.parquet').column(0).to_pylist())
byaddr=collections.defaultdict(set)
for l in gzip.open('cosa-share/county7_situs.tsv.gz','rt'):
  k,z,p,_=l.rstrip('\n').split('\t'); byaddr[addr_norm.norm(k)].add(p)
c=collections.Counter(); rng=collections.Counter(); ex=[]
for l in open('cosa-run/pts.jsonl'):
  r=json.loads(l); ids=[q for q in r['parcels'] if q['PropID'] and not q['PropID'].startswith('-')]
  if len(ids)!=1 or ids[0]['PropID'] in L: continue
  q=ids[0]; rng[int(q['PropID'])//100000]+=1
  s=re.sub(r' SAN ANTONIO,? TX.*$|,.*$','',q['Situs'])
  hit=byaddr.get(addr_norm.norm(s)) if s else None
  c['situs_blank' if not s else ('addr_in_county7_other_id' if hit else 'addr_not_in_county7')]+=1
  if hit and len(ex)<10: ex.append((q['PropID'],q['Situs'],sorted(hit)))
print(c); print(sorted(rng.items())); print(*ex,sep='\n')
