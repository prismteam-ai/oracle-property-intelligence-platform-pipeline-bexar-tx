# Match #197 no-sale properties to TDHCA MH ownership records by HUD label/seal (exact), report link rate.
import duckdb,glob,zipfile,io,csv,re,collections,json,sys
c=duckdb.connect('/tmp/bx/bx.duckdb')
rows=[]
for z in sorted(glob.glob('/tmp/bx/tdhca/*.zip')):
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            for r in csv.DictReader(io.TextIOWrapper(zf.open(n),encoding='latin1')):
                rows.append(r)
print('tdhca rows',len(rows))
lab=collections.defaultdict(list)
for r in rows:
    for k in ('Label1','Label2','Label3'):
        v=(r.get(k) or '').strip().upper().replace(' ','')
        if v: lab[v].append(r)
ns=c.sql("select pid, legal, situs, property_type, property_usage_type from ns").fetchall()
LRE=re.compile(r'LABEL\s*(?:#|NO\.?|NUMBER)?\s*:?\s*#?\s*([A-Z]{3}\s?\d{6,7})')
labowners=collections.defaultdict(set)
for pid,legal in c.sql("select pid, legal from p").fetchall():
    for x in LRE.findall((legal or '').upper()): labowners[x.replace(' ','')].add(pid)
haslab=0; hits={}; shared=0
for pid,legal,situs,pt,use in ns:
    ls=[x.replace(' ','') for x in LRE.findall((legal or '').upper())]
    if not ls: continue
    haslab+=1
    if any(labowners[l]!={pid} for l in ls): shared+=1; continue  # one-to-one: label cited by exactly this property
    m=[r for l in ls for r in lab.get(l,[])]
    if m: hits[pid]=dict(labels=ls,situs=situs,legal=legal,recs=[{k:r[k] for k in ('CertNum','CertDate','SaleDate','OwnerName','SellerName','Loc_Addr1','Loc_City','Label1','Serial1','Election_Type','Cert_Status','Issue_Date')} for r in m])
print('nosale with label',haslab,'label shared with another property',shared,'hit',len(hits))
dated=sum(1 for h in hits.values() if any(re.match(r'\d\d/\d\d/\d{4}',r['SaleDate'] or '') for r in h['recs']))
print('hit with a sale date',dated)
json.dump(hits,open('/tmp/bx/mh_hits.json','w'))
# Fallback for mobile-home rows without a label hit: TDHCA location address = #197 situs (number + street), unique both ways.
def akey(s):
    s=(s or '').upper().split(',')[0]; s=re.sub(r'\b(LOT|SPACE|SP|UNIT|#)\s*\S+','',s); s=re.sub(r'[^A-Z0-9 ]',' ',s)
    t=s.split(); return ' '.join(t[:3]) if t and t[0].isdigit() and len(t)>1 else None
byaddr=collections.defaultdict(list)
for r in rows:
    k=akey(r.get('Loc_Addr1'))
    if k: byaddr[k].append(r)
mh=c.sql(r"select pid, ns.situs, ns.legal from nosale_c join ns using(pid) where nosale_c.cls='mobile_home_or_park_space'").fetchall()
sit_count=collections.Counter(akey(s) for (s,) in c.sql("select unnormalized_address from '/tmp/bx/address.parquet' where source_http_request like '%hgo.harrisgovern%'").fetchall())
ahits={}
for pid,situs,legal in mh:
    if pid in hits: continue
    k=akey(situs)
    if not k or sit_count[k]!=1: continue
    recs=byaddr.get(k)
    if recs and len({(r.get('Label1') or r.get('Serial1')) for r in recs})==1:
        ahits[pid]=dict(labels=[],situs=situs,legal=legal,recs=[{x:r[x] for x in ('CertNum','CertDate','SaleDate','OwnerName','SellerName','Loc_Addr1','Loc_City','Label1','Serial1','Election_Type','Cert_Status','Issue_Date')} for r in recs])
print('address-fallback hits',len(ahits))
json.dump(ahits,open('/tmp/bx/mh_addr_hits.json','w'))
