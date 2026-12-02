"""First-permit parcels of ownership CSV vs installation CSV (same matcher), split by jurisdiction."""
import sys,csv,json,glob,re,collections
sys.path.insert(0,'/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
from match import load_situs, match
import pyarrow.parquet as pq
A='/Users/utkuozdil/bexar-data/atlas199/'; C='/Users/utkuozdil/bexar-data/permits-issuers2/'
have=set(pq.read_table(A+'pi199_parcel.parquet',columns=['parcel_identifier']).column(0).to_pylist())
juris={}
for f in glob.glob(C+'unincorporated-bexar/bexar-mat-nocosa/*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f)).get('features',[]):
        a=ft['attributes']; p=(a.get('PropID') or '').strip()
        if p: juris[p]=re.sub(r'^(CITY|TOWN) OF ','',(a.get('City') or '').strip().upper()) or 'UNINCORPORATED'
idx=load_situs()
def first(f,ac,zc):
    s=set()
    for r in csv.DictReader(open(f)):
        m=match(idx,r[ac] or '',(r[zc] or '')[:5] or None)
        if m and m[0][0] not in have: s.add(m[0][0])
    return s
D=C+'countywide/'
own=first(D+'tdhca-mh-ownership/mh-ownership-bexar.csv','addr_clean','zip5')
ins=first(D+'tdhca-mh-installations/mh-install-bexar.csv','addr_clean','site_zip')
new=own-ins; J=lambda s: dict(collections.Counter(juris.get(p,'SAN ANTONIO') for p in s).most_common())
print(json.dumps({'ownership_first':len(own),'installation_first':len(ins),'ownership_not_in_installation':len(new),'union':len(own|ins),
  'new_by_juris':J(new),'ownership_by_juris':J(own)},indent=1))
