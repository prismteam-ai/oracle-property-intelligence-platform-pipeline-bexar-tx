"""Estimate permits/properties BuildSA adds beyond the published Bexar property_improvement group.
Usage: python -I buildsa_estimate.py <raw-dir> [<raw-dir>...]  -> JSON summary on stdout."""
import csv, glob, json, re, sys, collections
import pyarrow.parquet as pq
A = '/Users/utkuozdil/bexar-data/atlas'
SUF = {'STREET':'ST','AVENUE':'AVE','DRIVE':'DR','ROAD':'RD','LANE':'LN','COURT':'CT','PLACE':'PL','BOULEVARD':'BLVD','CIRCLE':'CIR','TRAIL':'TRL','PARKWAY':'PKWY','HIGHWAY':'HWY','TERRACE':'TER','WAY':'WAY','COVE':'CV','RUN':'RUN','PASS':'PASS','LOOP':'LOOP','PATH':'PATH','POINT':'PT','CROSSING':'XING','HILL':'HL','PARK':'PARK','SQUARE':'SQ','VIEW':'VW','RIDGE':'RDG','BEND':'BND','GLEN':'GLN','HOLLOW':'HOLW','MEADOW':'MDW','CREEK':'CRK','GROVE':'GRV','PLAZA':'PLZ','EXPRESSWAY':'EXPY','FREEWAY':'FWY','NORTH':'N','SOUTH':'S','EAST':'E','WEST':'W'}
CITIES = sorted(['SAN ANTONIO','CITY OF SAN ANTONIO ETJ','SAN ANTONIO ETJ','CITY OF SAN ANTONIO','ALAMO HEIGHTS','BALCONES HEIGHTS','CASTLE HILLS','CHINA GROVE','CIBOLO','CONVERSE','ELMENDORF','FAIR OAKS RANCH','GREY FOREST','HELOTES','HILL COUNTRY VILLAGE','HOLLYWOOD PARK','KIRBY','LEON VALLEY','LIVE OAK','LYTLE','OLMOS PARK','SANDY OAKS','SCHERTZ','SELMA','SHAVANO PARK','SOMERSET','ST HEDWIG','SAINT HEDWIG','TERRELL HILLS','UNIVERSAL CITY','VON ORMY','WINDCREST','ADKINS','ATASCOSA','BOERNE','MACDONA','BULVERDE','GARDEN RIDGE','MARION','SAINT HEDWIG','LACKLAND AFB','RANDOLPH AFB','FORT SAM HOUSTON','JBSA'], key=len, reverse=True)
CITY_RE = re.compile(r'[,\s]+(?:' + '|'.join(re.escape(c) for c in CITIES) + r')\s*$')
def key(addr):
    if not addr: return None
    a = ' '.join(addr.upper().split())
    m = re.search(r',?\s*TX\s+(\d{5})', a)
    if not m: return None
    z = m.group(1); a = a[:m.start()]
    a = CITY_RE.sub('', a).strip(' ,')
    m = re.match(r'(\d+[A-Z]?)\s+(.+)$', a)
    if not m: return None
    num, street = m.groups()
    street = re.sub(r'\s+(APT|UNIT|STE|SUITE|BLDG|#).*$', '', street)
    toks = [SUF.get(t, t) for t in re.split(r'[\s.]+', street) if t]
    return f'{num} {" ".join(toks)} {z}'
SUFV = set(SUF.values()) - {'N','S','E','W'}
def bare(k):
    if not k: return None
    t = k.split(' ')
    if len(t) >= 4 and t[-2] in SUFV: return ' '.join(t[:-2] + t[-1:])
    return k
addr = pq.read_table(f'{A}/address.parquet', columns=['unnormalized_address', 'property_cid'])
idx = collections.defaultdict(set); bidx = collections.defaultdict(set)
for u, p in zip(addr.column('unnormalized_address').to_pylist(), addr.column('property_cid').to_pylist()):
    k = key(u)
    if k: idx[k].add(p); bidx[bare(k)].add(p)
pub = pq.read_table(f'{A}/permits/pi_property_improvement.parquet', columns=['permit_number', 'property_cid'])
pubn = set(pub.column('permit_number').to_pylist()); pubp = set(pub.column('property_cid').to_pylist())
NONPERMIT = re.compile(r'Application|Complaint|Investigation|Request|Inquiry|Verification|Contact Information|Board of Adjustment|Zoning|Plat|Determination|Bond|Case|Renewal|Extension|Periodic|Tag', re.I)
s = collections.Counter(); types = collections.Counter(); newprops = set(); allprops = set(); seen = set()
for d in sys.argv[1:]:
    for f in sorted(glob.glob(f'{d}/*.csv')):
        for r in csv.DictReader(open(f, encoding='utf-8-sig', errors='replace')):
            n = (r.get('Record Number') or '').strip()
            if not n or n in seen: continue
            seen.add(n); s['records'] += 1
            if 'TMP' in n: s['tmp'] += 1; continue
            if n in pubn: s['already_published'] += 1; continue
            t = r.get('Record Type') or ''
            if NONPERMIT.search(t): s['application_or_case'] += 1; continue
            if re.match(r'^\d+-\d+$', n): s['converted_hansen_copy'] += 1; continue  # legacy master (<accela seq>-<Hansen A/P#>)
            s['candidate_permits'] += 1; types[t] += 1
            k = key(r.get('Address')); ps = idx.get(k) if k else None
            if not ps and k:
                ps = bidx.get(bare(k))
                if ps and len(ps) == 1: s['linked_bare'] += 1
            if not ps: s['unlinked'] += 1; continue
            if len(ps) > 1: s['ambiguous'] += 1; continue
            p = next(iter(ps)); s['linked'] += 1; allprops.add(p)
            if p not in pubp: newprops.add(p)
s['linked_properties'] = len(allprops); s['properties_without_published_permits'] = len(newprops)
print(json.dumps({'counts': s, 'top_candidate_types': types.most_common(40)}, indent=1))
