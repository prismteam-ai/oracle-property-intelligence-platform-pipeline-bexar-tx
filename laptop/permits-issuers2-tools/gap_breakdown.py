import pyarrow.parquet as pq, json, glob, re, collections, sys
A='/Users/utkuozdil/bexar-data/atlas199/'; C='/Users/utkuozdil/bexar-data/permits-issuers2/'
prop=pq.read_table(A+'county_property.parquet',columns=['parcel_identifier','property_type','property_usage_type','property_structure_built_year','build_status']).to_pylist()
have=set(pq.read_table(A+'pi199_parcel.parquet',columns=['parcel_identifier']).column(0).to_pylist())
juris={}
for f in glob.glob(C+'unincorporated-bexar/bexar-mat-nocosa/*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f)).get('features',[]):
        a=ft['attributes']; pid=(a.get('PropID') or '').strip()
        if pid: juris[pid]=re.sub(r'^(CITY|TOWN) OF ','',(a.get('City') or '').strip().upper()) or 'UNINCORPORATED'
def jb(p): return juris.get(p,'SAN ANTONIO')
def yb(y):
    if not y: return 'unknown/none'
    y=int(y); return 'pre-1950' if y<1950 else '1950-1979' if y<1980 else '1980-1999' if y<2000 else '2000-2009' if y<2010 else '2010-2019' if y<2020 else '2020+'
def ty(r):
    t=(r['property_type'] or '')
    if t=='VacantLand' or r['build_status']=='VacantLand': return 'land'
    if 'Manufactured' in t or 'Mobile' in t: return 'mobile home'
    u=(r['property_usage_type'] or '')
    if u.startswith('Residential') or t in ('SingleFamily','Condominium','Townhouse','Duplex','MultiFamilyLessThan10','MultipleFamily'): return 'residential'
    return 'commercial/other'
tot=collections.Counter(); gap=collections.Counter(); bt=collections.defaultdict(collections.Counter); by=collections.defaultdict(collections.Counter); types=collections.Counter()
for r in prop:
    p=r['parcel_identifier']; j=jb(p); tot[j]+=1
    types[(r['property_type'],r['property_usage_type'])]+=1
    if p in have: continue
    gap[j]+=1; bt[j][ty(r)]+=1; by[j][yb(r['property_structure_built_year'])]+=1
out={'total':sum(tot.values()),'with_permit':len(have),'no_permit':sum(gap.values()),'rows':[]}
for j,n in gap.most_common():
    out['rows'].append({'juris':j,'parcels':tot[j],'no_permit':n,'pct_no_permit':round(100*n/tot[j],1),'type':dict(bt[j]),'year':dict(by[j])})
out['type_values']=[(str(k),v) for k,v in types.most_common(25)]
out['all_type']=dict(sum(bt.values(),collections.Counter())); out['all_year']=dict(sum(by.values(),collections.Counter()))
json.dump(out,open(sys.argv[1],'w'),indent=1)
print(out['total'],out['with_permit'],out['no_permit']); print(out['all_type']); print(out['all_year'])
for r in out['rows'][:32]: print(r['juris'],r['parcels'],r['no_permit'],r['pct_no_permit'],r['type'])
print(out['type_values'])
