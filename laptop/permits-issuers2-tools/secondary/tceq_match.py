import sys, csv, collections, json
sys.path.insert(0, '/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary')
from match import load_situs, match
GAP = {'LIVE OAK','HELOTES','ALAMO HEIGHTS','WINDCREST','TERRELL HILLS','SHAVANO PARK','OLMOS PARK','HILL COUNTRY VILLAGE','VON ORMY','SCHERTZ','SHERTZ','FAIR OAKS RANCH','KIRBY','SELMA','ELMENDORF','SANDY OAKS','CASTLE HILLS','SAINT HEDWIG','ST HEDWIG','HOLLYWOOD PARK','SOMERSET','CHINA GROVE','GREY FOREST','LYTLE','CIBOLO','ADKINS','ATASCOSA','SHAVANO RANCH','MARION','LA COSTE','LACOSTE'}
idx = load_situs()
D = '/Users/utkuozdil/bexar-data/permits-issuers2/countywide/'
res = {}
for name, f in [('txr15','tceq-central-registry/bexar_storm_txr15.csv'),('eapp','tceq-central-registry/bexar_eapp.csv'),('ossf','tceq-central-registry/bexar_ossf.csv'),('wqgp','tceq-wq-general-permits/bexar.csv')]:
    rows = list(csv.DictReader(open(D+f)))
    n_addr = 0; pc = collections.defaultdict(set); ids=set(); gaprows=collections.Counter()
    for r in rows:
        a = r.get('re_phys_loc_addr_line_1') or r.get('physaddr_deliv_txt') or ''
        z = r.get('re_phys_loc_addr_zip') or r.get('physaddr_zip') or ''
        m = match(idx, a, z)
        if not m:
            a2 = r.get('ai_phys_loc_addr_line_1',''); z2 = (r.get('ai_phys_loc_addr_zip_full') or '')[:5]
            m = match(idx, a2, z2) if a2 else []
        if a: n_addr += 1
        for pid, city in m[:1]:   # one parcel per row (first situs hit)
            pc[city].add(pid)
    gap = sum(len(v) for c, v in pc.items() if c in GAP); sa = len(pc.get('SAN ANTONIO', set()))
    res[name] = {'rows': len(rows), 'rows_with_addr': n_addr, 'matched_parcels': sum(len(v) for v in pc.values()), 'gap_city_parcels': gap, 'sa_addressed_parcels': sa,
                 'by_gap_city': {c: len(v) for c, v in sorted(pc.items(), key=lambda x: -len(x[1])) if c in GAP}}
print(json.dumps(res, indent=1))
