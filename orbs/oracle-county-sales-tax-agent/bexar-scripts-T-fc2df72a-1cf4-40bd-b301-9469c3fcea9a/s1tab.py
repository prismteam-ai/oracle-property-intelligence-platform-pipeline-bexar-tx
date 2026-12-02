import json,glob,collections,re,sys
import duckdb
c=duckdb.connect('/tmp/bx/bx.duckdb',read_only=True)
cls=dict(c.sql("select pid,cls from nosale_c").fetchall())
tab=collections.defaultdict(collections.Counter)
for f in glob.glob(sys.argv[1]+'/*.json'):
    r=json.load(open(f)); d=r.get('detail') or {}; k=cls.get(r['pid'])
    if r['detail_status']!=200: tab[k]['bcad_'+str(r['detail_status'])]+=1; continue
    o=d.get('Owner') or {}; v=d.get('Values') or {}
    ex={(e.get('ExemptionTypeCode') or '').strip() for e in d.get('Exemptions') or []}
    com=(d.get('PropertyComment') or '')+' '+(v.get('LegalDescription') or '')
    cr=d.get('PropertyCreatedDate') or ''
    name=(o.get('FullName') or '').upper()
    deeds=r.get('deeds') or []
    tab[k]['n']+=1
    if deeds: tab[k]['bcad_deeds>0']+=1
    if o.get('ConfidentialFlag')=='T': tab[k]['confidential']+=1
    if 'EX-XV' in ex or 'EX366' in ex or 'EX' in ex: tab[k]['total_exempt']+=1
    if re.search(r'CITY OF|STATE OF|COUNTY|HOUSING AUTH|CHURCH|DISTRICT|ISD\b|UNITED STATES|CEME|DIOCESE|ARCHBISHOP|HOA|ASSOCIATION|ASSN|CONDOMINIUM|COUNCIL OF CO',name): tab[k]['gov_church_assoc_owner']+=1
    if 'OV65' in ex: tab[k]['ov65']+=1
    if d.get('UdiOwners') or 'UDI' in com.upper(): tab[k]['udi']+=1
    if re.search(r'(?:19|20)\d{9}',com): tab[k]['cites_instrument']+=1
    if cr[:4].isdigit() and int(cr[:4])>=2015: tab[k]['created_2015+']+=1
    if (d.get('PropertyTypeCode') or {}).get('Code')=='MH': tab[k]['type_MH']+=1
for k,v in tab.items(): print(k,dict(v))
