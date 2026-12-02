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
idx=load_situs(); D=C+'countywide/'
S={'twdb_sdr_water':(D+'twdb-sdr/sdr-wells-bexar-water-pid.csv','pid',None),
   'tdhca_mh_install':(D+'tdhca-mh-installations/mh-install-bexar.csv','addr_clean','site_zip'),
   'fema_loma':(D+'fema-nfhl-loma/loma-bexar.csv','address',None),
   'cosa_row_issued':(D+'cosa-agol-row-demo/row-permitting-issued.csv','addr','zip'),
   'cosa_demo_legacy':(D+'cosa-agol-row-demo/demo-permits.csv','Address',None),
   'txdot_signs':(D+'txdot-commercial-signs/signs-bexar-near.csv','near_pid',None)}
sets={}
for k,(f,col,z) in S.items():
    s=set()
    for r in csv.DictReader(open(f)):
        if z is None and col in ('pid','near_pid'):
            p=(r[col] or '').strip()
        else:
            m=match(idx,r[col] or '',((r.get(z) or '')[:5] or None) if z else None); p=m[0][0] if m else ''
        if p and p not in have: s.add(p)
    sets[k]=s
out={'per_source_first':{k:len(v) for k,v in sets.items()}}
perm=['tdhca_mh_install','cosa_row_issued','cosa_demo_legacy','txdot_signs']
for name,keys in (('all',list(sets)),('permits_only',perm),('county_track_core',['twdb_sdr_water','tdhca_mh_install','fema_loma'])):
    u=set().union(*[sets[k] for k in keys]); out[name]={'first_permit_parcels':len(u),'by_juris':dict(collections.Counter(juris.get(p,'SAN ANTONIO') for p in u).most_common(12))}
json.dump(out,open(C+'_research/county-bulk-union.json','w'),indent=1); print(json.dumps(out,indent=1))
