import pyarrow.parquet as pq, pyarrow.compute as pc, glob, json, re
B='/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged/'
T=lambda t, cols=None: pq.read_table(glob.glob(B+t+'/*.parquet')[0], columns=cols)
ids=[json.loads(l)['pid'] for l in open('/home/user/levers/review/owner-flags.jsonl') if json.loads(l).get('conf')=='T']
prop=T('property',['parcel_identifier','property_cid']).to_pylist()
pc_of={r['parcel_identifier']:r['property_cid'] for r in prop if r['parcel_identifier'] in ids}
cids=set(pc_of.values())
def rows(t, cols=None):
    tb=T(t, cols); return [r for r in tb.filter(pc.is_in(tb['property_cid'], value_set=__import__('pyarrow').array(list(cids)))).to_pylist()]
person=rows('person'); company=rows('company'); addr=rows('address') if 'property_cid' in pq.read_schema(glob.glob(B+'address/*.parquet')[0]).names else []
pma=rows('person_has_mailing_address'); cma=rows('company_has_mailing_address'); shp=rows('sales_history_has_person'); shc=rows('sales_history_has_company'); sales=rows('sales_history')
host=lambda u: (re.search(r'https?://([^/"\\]+)', json.dumps(u)) or [None,None])[1]
for pid in ids:
    c=pc_of.get(pid)
    if not c: print(pid, 'NOT in #197'); continue
    P=[r for r in person if r['property_cid']==c]; C=[r for r in company if r['property_cid']==c]
    sale_p={r['to_cid'] for r in shp if r['property_cid']==c}; sale_c={r['to_cid'] for r in shc if r['property_cid']==c}
    mail_p={r['from_cid'] for r in pma if r['property_cid']==c}; mail_c={r['from_cid'] for r in cma if r['property_cid']==c}
    named=lambda r: bool(r.get('first_name') or r.get('last_name') or r.get('name'))
    def desc(rs, sale, mail):
        out=[]
        for r in rs:
            role=('sale' if r['cid'] in sale else '')+('+mailing' if r['cid'] in mail else '') or 'unlinked'
            out.append(f"{role}:{'named' if named(r) else 'noname'}:{host(r.get('source_http_request'))}")
        from collections import Counter; return dict(Counter(out))
    nmail=len([r for r in pma+cma if r['property_cid']==c])
    print(pid, 'persons', desc(P, sale_p, mail_p), 'companies', desc(C, sale_c, mail_c), 'mailing links', nmail, 'sales', len([s for s in sales if s['property_cid']==c]))
print('address table has property_cid:', bool(addr) or 'n/a')
print('--- extra')
import urllib.parse
for pid in ids:
    c=pc_of.get(pid)
    if not c: continue
    A=[r for r in addr if r['property_cid']==c]
    S=[r for r in person+company if r['property_cid']==c][:1]
    u=json.dumps(S[0]['source_http_request'])[:0] if S else ''
    print(pid, 'address rows', len(A), 'hosts', {host(r.get('source_http_request')) for r in A})
s=[r for r in person if r['property_cid'] in cids][0]['source_http_request']
print('sample sale-person source path (no query):', re.sub(r'\?.*','',json.dumps(s))[:160])
print('--- match vs BCAD owner (booleans only)')
import zipfile
F=rows('file'); PR=[r for r in T('property').to_pylist() if r['property_cid'] in cids]
tok=lambda s: set(re.findall(r'[A-Z0-9]+', (s or '').upper()))-{'AND','THE','OF','LLC','INC','TRUST','ETAL','ET','AL','L','C'}
for pid in ids:
    c=pc_of.get(pid)
    if not c: continue
    d=json.loads(zipfile.ZipFile(f'/tmp/h1zips/{pid}.zip').read(f'{pid}.json'))
    o=((d.get('detail_2026') or {}).get('response') or {}).get('Owner') or {}
    own=tok(o.get('FullName')); mail=tok(' '.join(str(o.get(k) or '') for k in ('AddressLine1','AddressLine2','AddressLine3')))
    hits={}
    sale_of={r['to_cid']:r['from_cid'] for r in shp+shc if r['property_cid']==c}
    dates={s['cid']:s['ownership_transfer_date'] for s in sales if s['property_cid']==c}
    latest=max(dates, key=lambda k: dates[k] or '') if dates else None
    for r in [r for r in person+company if r['property_cid']==c]:
        n=tok(' '.join(str(r.get(k) or '') for k in ('first_name','last_name','name')))
        if n and len(n & own) >= min(2, len(n)):
            hits.setdefault('person' if 'first_name' in r else 'company', []).append('latest-sale' if sale_of.get(r['cid'])==latest else 'older-sale')
    ftxt=' '.join(str(r.get('name') or '')+' '+str(r.get('original_url') or '') for r in F if r['property_cid']==c)
    ptxt=' '.join(str(r.get(k) or '') for r in PR if r['property_cid']==c for k in ('property_legal_description_text','subdivision'))
    print(pid, 'owner-name match in:', hits or 'none', '| owner tokens in file table:', len(own & tok(ftxt)) >= 2, '| in property text:', len(own & tok(ptxt)) >= 2, '| mailing addr tokens in published address:', len((mail - {'TX','SAN','ANTONIO'}) & tok(' '.join(str(a.get('unnormalized_address') or '') + ' ' + str(a.get('street_name') or '') for a in addr if a['property_cid']==c))) >= 2, '| has mailing addr in BCAD:', bool(mail))
