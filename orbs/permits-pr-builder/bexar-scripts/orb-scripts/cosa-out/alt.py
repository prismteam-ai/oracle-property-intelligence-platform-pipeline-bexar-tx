# Informational only: what class A would give if parcels outside county7 were allowed, matching against live BCAD Situs.
import json,re,sys,collections,glob,pyarrow.parquet as pq
sys.path.insert(0,'cosa-run/lib'); import addr_norm
DIRS=set(addr_norm.DIR_ABBR)
def toks(s):
  s=re.sub(r",.*$","", " ".join(str(s or "").upper().split())); t=addr_norm.norm(s).split() if s else []
  return t if len(t)>=2 and re.fullmatch(r"\d+[A-Z]?",t[0]) else None
def same(a,b):
  if not a or not b or a[0]!=b[0]: return False
  return a==b or (not (set(a)&DIRS) and [x for x in a if x not in DIRS]==[x for x in b if x not in DIRS])
CITIES='SAN ANTONIO|CONVERSE|LIVE OAK|HELOTES|SCHERTZ|UNIVERSAL CITY|LEON VALLEY|CHINA GROVE|ELMENDORF|VON ORMY|ATASCOSA|ADKINS|SAINT HEDWIG|ST HEDWIG|BOERNE|CIBOLO|SELMA|KIRBY|WINDCREST|BALCONES HEIGHTS|ALAMO HEIGHTS|OLMOS PARK|TERRELL HILLS|SHAVANO PARK|HOLLYWOOD PARK|CASTLE HILLS|SOMERSET|LYTLE|FAIR OAKS RANCH|MACDONA|HILL COUNTRY VILLAGE|GREY FOREST|SANDY OAKS|SAINT HEDWIG|BULVERDE|GARDEN RIDGE'
def city(s):
  s=re.sub(r',? TX( \d{5})?$','',s.strip()); s=re.sub(r',.*$','',s); return re.sub(r' ('+CITIES+')$','',s)
L=set(pq.read_table('cosa-share/county7_legal.parquet').column(0).to_pylist())
pts={}
for l in open('cosa-run/pts.jsonl'): r=json.loads(l); pts[(r['x'],r['y'])]=r
ag=collections.defaultdict(list)
for f in glob.glob('agol/pages/*.json'):
  for x in json.load(open(f))['features']: ag[(x['attributes']['Permit_Number'] or '').strip()].append(x['attributes'])
c=collections.Counter(); props=set()
for l in open('cosa-share/buildsa_still_unlinked.jsonl'):
  u=json.loads(l); n=u['permit_number']
  if n not in ag: continue
  pp={(a['X_COORD'],a['Y_COORD']) for a in ag[n]}
  hits=[tuple(sorted({q['PropID'] for q in pts[p]['parcels'] if q['PropID'] and not q['PropID'].startswith('-')})) for p in pp]
  if any(len(h)!=1 for h in hits) or len(set(hits))!=1: continue
  pid=hits[0][0]
  if pid in L: continue
  sit=[toks(city(q['Situs'])) for p in pp for q in pts[p]['parcels']]
  sit=[s for s in sit if s]
  bk=toks(u['key'])
  ok=bk and any(same(bk,s) for s in sit) and all(any(same(toks(a['Address']),s) for s in sit) for a in ag[n])
  c['ok' if ok else 'addr_fail']+=1
  if ok: props.add(pid)
print(c,'props',len(props))
