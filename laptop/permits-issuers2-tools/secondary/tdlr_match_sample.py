import sys, re, html, glob, json, collections
sys.path.insert(0, '/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
from match import load_situs, match
idx = load_situs()
rows = {r['ProjectNumber']: r for r in json.load(open('/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary/tdlr2/all_rows.json'))}
n = 0; addr = 0; pids = set(); bycity = collections.Counter(); situscity = collections.Counter(); out = []
samp=['/Users/utkuozdil/bexar-data/permits-issuers2/countywide/tdlr-tabs/detail/'+l.split('\t')[1].strip() for l in open('/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary/tdlr2/detail_sample.tsv')]
import os
for f in [x for x in samp if os.path.exists(x)]:
    t = open(f, errors='ignore').read(); n += 1
    s = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t)))
    m = re.search(r'Location Address: (.*?) Location County', s)
    if not m: continue
    a = m.group(1).strip(); addr += 1
    z = re.search(r'(\d{5})(?:-\d{4})?\s*$', a); street = re.split(r',?\s+(?:Hill\ Country\ Village|Fair\ Oaks\ Ranch|Balcones\ Heights|Hollywood\ Park|Universal\ City|Alamo\ Heights|Terrell\ Hills|Castle\ Hills|Shavano\ Park|Saint\ Hedwig|St\.\ Hedwig|Grey\ Forest|Leon\ Valley|China\ Grove|San\ Antonio|Olmos\ Park|Sandy\ Oaks|St\ Hedwig|La\ Vernia|Windcrest|Live\ Oak|Elmendorf|Von\ Ormy|Bulverde|Converse|Somerset|Atascosa|Schertz|Macdona|Helotes|Boerne|Adkins|Marion|Cibolo|Kirby|Selma|Lytle),\s*TX', a, flags=re.I)[0]
    mm = match(idx, street, z.group(1) if z else None)
    pn = f.split('/')[-1][:-5]
    if mm:
        pids.add(mm[0][0]); situscity[mm[0][1]] += 1
    bycity[rows.get(pn, {}).get('_city')] += 1
    out.append((pn, a, mm[0] if mm else None))
print(json.dumps({'details': n, 'with_address': addr, 'matched_rows': sum(1 for o in out if o[2]), 'distinct_parcels': len(pids), 'situs_city_of_matches': situscity.most_common()}, indent=1))
nm=[o for o in out if not o[2]]
for o in nm[:15]: print(o)
print('by tdlr city', bycity.most_common())
