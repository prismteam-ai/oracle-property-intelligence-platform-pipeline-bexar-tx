"""Attribute matched parcels (BCAD PropID) of each captured source to a jurisdiction via the County MAT_NoCOSA layer
(City field; blank = unincorporated; PropID absent = City of San Antonio). Excludes parcels already holding a published permit."""
import sys, json, glob, csv, re, html, gzip, collections
sys.path.insert(0, '/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
from match import load_situs, match
C = '/Users/utkuozdil/bexar-data/permits-issuers2/'
juris = {}
pages = 0
for f in glob.glob(C + 'unincorporated-bexar/bexar-mat-nocosa/*.json'):
    if f.endswith('.receipt.json') or f.endswith('.404.json'): continue
    d = json.load(open(f)); pages += 1
    for ft in d.get('features', []):
        a = ft['attributes']; pid = (a.get('PropID') or '').strip()
        if pid: juris[pid] = re.sub(r'^(CITY|TOWN) OF ', '', (a.get('City') or '').strip().upper()) or 'UNINCORPORATED'
import pyarrow.parquet as pq
A = '/Users/utkuozdil/bexar-data/atlas/'
have = set(pq.read_table(A + 'permits/pi_property_improvement.parquet', columns=['property_cid']).column(0).to_pylist())
p2c = {}
for r in csv.DictReader(gzip.open('/Users/utkuozdil/bexar-data/permits-issuers2-tools/situs.csv.gz', 'rt')): p2c[r['parcel_identifier']] = r['property_cid']
idx = load_situs()
def J(pid): return juris.get(pid, 'SAN ANTONIO')
src = collections.defaultdict(set)
D = C + 'countywide/'
for name, f in [('tceq_txr15', 'tceq-central-registry/bexar_storm_txr15.csv'), ('tceq_eapp', 'tceq-central-registry/bexar_eapp.csv'), ('tceq_wqgp', 'tceq-wq-general-permits/bexar.csv')]:
    for r in csv.DictReader(open(D + f)):
        a = r.get('re_phys_loc_addr_line_1') or r.get('physaddr_deliv_txt') or ''; z = r.get('re_phys_loc_addr_zip') or r.get('physaddr_zip') or ''
        m = match(idx, a, z)
        if not m and r.get('ai_phys_loc_addr_line_1'): m = match(idx, r['ai_phys_loc_addr_line_1'], (r.get('ai_phys_loc_addr_zip_full') or '')[:5])
        if m: src[name].add(m[0][0])
for f in glob.glob(D + 'tdlr-tabs/detail/*.html'):
    s = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', open(f, errors='ignore').read())))
    m = re.search(r'Location Address: (.*?) Location County', s)
    if not m: continue
    a = m.group(1).strip(); z = re.search(r'(\d{5})(?:-\d{4})?\s*$', a)
    street = re.split(r',?\s+(?:Hill\ Country\ Village|Fair\ Oaks\ Ranch|Balcones\ Heights|Hollywood\ Park|Universal\ City|Alamo\ Heights|Terrell\ Hills|Castle\ Hills|Shavano\ Park|Saint\ Hedwig|St\.\ Hedwig|Grey\ Forest|Leon\ Valley|China\ Grove|San\ Antonio|Olmos\ Park|Sandy\ Oaks|St\ Hedwig|La\ Vernia|Windcrest|Live\ Oak|Elmendorf|Von\ Ormy|Bulverde|Converse|Somerset|Atascosa|Schertz|Macdona|Helotes|Boerne|Adkins|Marion|Cibolo|Kirby|Selma|Lytle),\s*TX', a, flags=re.I)[0]
    mm = match(idx, street, z.group(1) if z else None)
    if mm: src['tdlr_tabs'].add(mm[0][0])
for f in glob.glob(C + 'unincorporated-bexar/bexar-fm-agol/firework-stands/page-*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f)).get('features', []):
        a = ft['attributes']; ma = (a.get('Match_addr') or '').split(',')
        zz = ma[-1].strip() if len(ma) >= 3 else None
        mm = match(idx, ma[0] if ma[0] else (a.get('Location') or ''), zz)
        if mm: src['fm_fireworks'].add(mm[0][0])
out = {'mat_pages': pages, 'mat_parcels': len(juris), 'sources': {}}
allnew = collections.Counter(); union = set()
for name, pids in src.items():
    new = {p for p in pids if p2c.get(p) not in have and J(p) != 'SAN ANTONIO'}
    union |= new
    out['sources'][name] = {'matched_parcels': len(pids), 'new_outside_sa': len(new), 'by_juris': dict(collections.Counter(J(p) for p in new).most_common())}
out['union_new_outside_sa'] = len(union); out['union_by_juris'] = dict(collections.Counter(J(p) for p in union).most_common())
print(json.dumps(out, indent=1))
