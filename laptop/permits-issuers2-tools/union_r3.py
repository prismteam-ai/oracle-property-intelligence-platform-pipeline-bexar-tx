"""Union of first-permit parcels (no permit in Atlas #199) across ALL session-2 captures, by evidence tier."""
import sys, csv, json, glob, re, html, collections
sys.path.insert(0, '/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
from match import load_situs, match
import pyarrow.parquet as pq
A='/Users/utkuozdil/bexar-data/atlas199/'; C='/Users/utkuozdil/bexar-data/permits-issuers2/'; S=C+'san-antonio/'; D=C+'countywide/'
have=set(pq.read_table(A+'pi199_parcel.parquet',columns=['parcel_identifier']).column(0).to_pylist())
allp=set(pq.read_table(A+'county_parcel.parquet',columns=['parcel_identifier']).column(0).to_pylist())
juris={}
for f in glob.glob(C+'unincorporated-bexar/bexar-mat-nocosa/*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f)).get('features',[]):
        a=ft['attributes']; p=(a.get('PropID') or '').strip()
        if p: juris[p]=re.sub(r'^(CITY|TOWN) OF ','',(a.get('City') or '').strip().upper()) or 'UNINCORPORATED'
idx=load_situs()
def csvset(f,col,z=None,pid=False):
    s=set()
    for r in csv.DictReader(open(f,newline='',errors='ignore')):
        if pid:
            p=str(r.get(col) or '').strip().split('.')[0]
            if p in allp: s.add(p)
        else:
            m=match(idx,r.get(col) or '',((r.get(z) or '')[:5] or None) if z else None)
            if m: s.add(m[0][0])
    return s
src={}
# Tier A: permits issued by a jurisdiction
src['A sa_demolition_1998_2020']=csvset(S+'arcgis-demolitionlocations/demo.csv','PropID',pid=True)
src['A sa_dsd_demo_2020_2022']=csvset(S+'arcgis-dsd-demopermits-220810/dsd_demo.csv','Address','Zip_Code')
src['A sa_row_permits_12mo']=csvset(S+'arcgis-row-permitting/row_issued.csv','addr','zip')
src['A olmos_park_permit_report']=csvset(C+'olmos-park/civicclerk-council-packets/_permit_rows.csv','address')
s=set()
for f in glob.glob(C+'unincorporated-bexar/bexar-fm-agol/firework-stands/page-*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f))['features']:
        ma=(ft['attributes'].get('Match_addr') or '').split(',')
        m=match(idx,ma[0],ma[-1].strip() if len(ma)>=3 else None)
        if m: s.add(m[0][0])
src['A bexar_fm_firework_stands']=s
# Tier B: applications / approvals / state registrations / determinations / connections
src['B sa_applications_2026_nogs']=csvset(S+'ckan-lbd/apps_nogs.csv','addr','zip')
src['B sa_historic_coa_2014_2026']=csvset(S+'arcgis-certificates-of-appropriateness/coa.csv','Property_ID',pid=True)
src['B sa_bsb_demolition_orders']=csvset(S+'arcgis-bsb-orders/'+[x for x in __import__('os').listdir(S+'arcgis-bsb-orders') if x.endswith('.csv')][0],'PropID',pid=True) if any(x.endswith('.csv') for x in __import__('os').listdir(S+'arcgis-bsb-orders')) else set()
src['B tdhca_mh_installations']=csvset(D+'tdhca-mh-installations/mh-install-bexar.csv','addr_clean','site_zip')
src['B tdhca_mh_ownership']=csvset(D+'tdhca-mh-ownership/mh-ownership-bexar.csv','addr_clean','zip5')
src['B twdb_water_well_reports']=csvset(D+'twdb-sdr/sdr-wells-bexar-water-pid.csv','pid',pid=True)
src['B fema_loma']=csvset(D+'fema-nfhl-loma/loma-bexar.csv','address')
src['B fair_oaks_ranch_meter_installs']=csvset(C+'fair-oaks-ranch/arcgis-lcr-service-lines/_rows.csv','addr','zip')
src['B alamo_heights_arb_cases']=csvset(C+'alamo-heights/arb-results/_case_rows.csv','address','zip')
for name,f,a,z in [('B tceq_txr15',D+'tceq-central-registry/bexar_storm_txr15.csv','re_phys_loc_addr_line_1','re_phys_loc_addr_zip'),('B tceq_eapp',D+'tceq-central-registry/bexar_eapp.csv','re_phys_loc_addr_line_1','re_phys_loc_addr_zip'),('B tceq_wqgp',D+'tceq-wq-general-permits/bexar.csv','physaddr_deliv_txt','physaddr_zip')]:
    try: src[name]=csvset(f,a,z)
    except Exception as e: print(name,e)
s=set()
for f in glob.glob(D+'tdlr-tabs/detail/*.html'):
    t=re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',open(f,errors='ignore').read())))
    m=re.search(r'Location Address: (.*?) Location County',t)
    if not m: continue
    ad=m.group(1).strip(); z=re.search(r'(\d{5})(?:-\d{4})?\s*$',ad)
    st=re.split(r',?\s+(?:Hill\ Country\ Village|Fair\ Oaks\ Ranch|Balcones\ Heights|Hollywood\ Park|Universal\ City|Alamo\ Heights|Terrell\ Hills|Castle\ Hills|Shavano\ Park|Saint\ Hedwig|St\.\ Hedwig|Grey\ Forest|Leon\ Valley|China\ Grove|San\ Antonio|Olmos\ Park|Sandy\ Oaks|St\ Hedwig|La\ Vernia|Windcrest|Live\ Oak|Elmendorf|Von\ Ormy|Bulverde|Converse|Somerset|Atascosa|Schertz|Macdona|Helotes|Boerne|Adkins|Marion|Cibolo|Kirby|Selma|Lytle),\s*TX', ad, flags=re.I)[0]
    mm=match(idx,st,z.group(1) if z else None)
    if mm: s.add(mm[0][0])
src['B tdlr_tabs']=s
first={k:{p for p in v if p not in have} for k,v in src.items()}
out={'baseline_with_permit':len(have),'per_source':{k:{'matched':len(src[k]),'first':len(first[k])} for k in src}}
for tier in ('A','B'):
    u=set().union(*[v for k,v in first.items() if k.startswith(tier)]); out['tier_'+tier]={'first_permit_parcels':len(u),'by_juris':dict(collections.Counter(juris.get(p,'SAN ANTONIO') for p in u).most_common())}
u=set().union(*first.values()); out['all']={'first_permit_parcels':len(u),'by_juris':dict(collections.Counter(juris.get(p,'SAN ANTONIO') for p in u).most_common())}
out['pct_after_A']=round(100*(len(have)+out['tier_A']['first_permit_parcels'])/752257,2); out['pct_after_all']=round(100*(len(have)+len(u))/752257,2)
json.dump(out,open(C+'_research/union-r3.json','w'),indent=1)
open(C+'_research/union-r3-pids.txt','w').write('\n'.join(sorted(u)))
print(json.dumps({k:v for k,v in out.items() if k!='all'},indent=1)); print('ALL',out['all']['first_permit_parcels'],out['pct_after_A'],out['pct_after_all'])
