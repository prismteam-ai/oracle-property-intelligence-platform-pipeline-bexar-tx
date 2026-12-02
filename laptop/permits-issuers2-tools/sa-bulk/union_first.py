#!/usr/bin/env python3
"""Union of first-permit parcels across sa-bulk captures (same rules as first_permit.py)."""
import sys, csv, collections
sys.path.insert(0, '/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
import pyarrow.parquet as pq
from match import load_situs, match
A='/Users/utkuozdil/bexar-data/atlas199/'; S='/Users/utkuozdil/bexar-data/permits-issuers2/san-antonio/'
have=set(pq.read_table(A+'pi199_parcel.parquet',columns=['parcel_identifier']).column(0).to_pylist())
allp=set(pq.read_table(A+'county_parcel.parquet',columns=['parcel_identifier']).column(0).to_pylist())
idx=load_situs()
src={'demolition_1998_2020':('arcgis-demolitionlocations/demo.csv','pid','PropID',None),
 'coa_2014_2026':('arcgis-certificates-of-appropriateness/coa.csv','pid','Property_ID',None),
 'row_permits_12mo':('arcgis-row-permitting/row_issued.csv','addr','addr','zip'),
 'apps_2026_nogaragesale':('ckan-lbd/apps_nogs.csv','addr','addr','zip'),
 'dsd_demo_2020_2022':('arcgis-dsd-demopermits-220810/dsd_demo.csv','addr','Address','Zip_Code')}
sets={}
for k,(f,m,c,z) in src.items():
    s=set()
    for r in csv.DictReader(open(S+f,newline='',errors='ignore')):
        if m=='pid':
            p=str(r.get(c) or '').strip().split('.')[0]
            if p in allp: s.add(p)
        else:
            mm=match(idx,r.get(c) or '',(r.get(z) or '')[:5] or None)
            if mm: s.add(mm[0][0])
    sets[k]={p for p in s if p not in have}; print(k,len(sets[k]))
u=set().union(*sets.values()); print('UNION first-permit parcels',len(u))
for k in sets: print(' unique to',k,len(sets[k]-set().union(*[v for kk,v in sets.items() if kk!=k])))
open('union_first_permit_pids.txt','w').write('\n'.join(sorted(u)))
