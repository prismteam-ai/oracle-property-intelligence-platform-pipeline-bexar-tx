import json,sys,re,collections,datetime
rows=[f['attributes'] for f in json.load(open(sys.argv[1]))]
def m(v): return None if v is None else datetime.datetime.utcfromtimestamp(v/1000).strftime('%Y-%m')
def cls(r):
    p=(r['PLAT_ID'] or '').strip(); n=(r['PROJECT_NAME'] or '')
    if re.search(r'prop|lot\b|lot ',p,re.I) or re.search(r'\(lot|lot \d',n,re.I): return 'parcel_hint'
    if re.search(r'\(HB|\bHB\b',n): return 'homebuilder_HB'
    if re.match(r'^\d{6}(-[A-Z])?$',p): return 'plat_single'
    if p=='': return 'no_plat'
    return 'plat_other'
for fld in ['ISSUED_DATE','ANTICIPATED_START_DATE','ANTICIPATED_STOP_DATE']:
    c=collections.Counter(m(r[fld]) for r in rows)
    ks=sorted(k for k in c if k)
    print(fld,'null=',c[None],'range',ks[:1],ks[-1:])
c=collections.defaultdict(collections.Counter)
for r in rows:
    c[m(r['ISSUED_DATE'])][cls(r)]+=1
cats=['plat_single','plat_other','homebuilder_HB','parcel_hint','no_plat']
print('month\ttotal\t'+'\t'.join(cats))
for k in sorted(c, key=lambda x: x or '0'):
    if k is None or '2018-06'<=k<='2026-12':
        print(f"{k}\t{sum(c[k].values())}\t"+'\t'.join(str(c[k][x]) for x in cats))
