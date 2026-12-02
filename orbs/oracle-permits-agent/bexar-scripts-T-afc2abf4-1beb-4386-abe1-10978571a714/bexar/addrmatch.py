"""Address normalization + unique BCAD situs matching helpers (Bexar)."""
import re, duckdb

SUF = {'STREET':'ST','ST':'ST','DRIVE':'DR','DR':'DR','ROAD':'RD','RD':'RD','LANE':'LN','LN':'LN',
 'AVENUE':'AVE','AVE':'AVE','AV':'AVE','BOULEVARD':'BLVD','BLVD':'BLVD','COURT':'CT','CT':'CT','CIRCLE':'CIR','CIR':'CIR',
 'TRAIL':'TRL','TRL':'TRL','PLACE':'PL','PL':'PL','WAY':'WAY','PARKWAY':'PKWY','PKWY':'PKWY','HIGHWAY':'HWY','HWY':'HWY',
 'COVE':'CV','CV':'CV','PASS':'PASS','PATH':'PATH','RUN':'RUN','LOOP':'LOOP','BEND':'BND','BND':'BND','CREST':'CRST','CRST':'CRST',
 'TERRACE':'TER','TER':'TER','POINT':'PT','PT':'PT','RIDGE':'RDG','RDG':'RDG','TRACE':'TRCE','TRCE':'TRCE','HILL':'HL','HL':'HL',
 'HILLS':'HLS','HLS':'HLS','VIEW':'VW','VW':'VW','GLEN':'GLN','GLN':'GLN','SQUARE':'SQ','CROSSING':'XING','XING':'XING',
 'MEADOW':'MDW','MDW':'MDW','MEADOWS':'MDWS','SPRINGS':'SPGS','SPGS':'SPGS','HOLLOW':'HOLW','HOLW':'HOLW','VALLEY':'VLY','VLY':'VLY',
 'CANYON':'CYN','CYN':'CYN','PARK':'PARK','GATE':'GT','GT':'GT','FOREST':'FRST','FRST':'FRST','OAKS':'OAKS','ROW':'ROW','WALK':'WALK',
 'LANDING':'LNDG','LNDG':'LNDG','HEIGHTS':'HTS','HTS':'HTS','ESTATES':'ESTS','RANCH':'RNCH','RNCH':'RNCH','CREEK':'CRK','CRK':'CRK',
 'PEAK':'PEAK','MESA':'MESA','VISTA':'VIS','VIS':'VIS','SPUR':'SPUR','EXPRESSWAY':'EXPY','FREEWAY':'FWY','FWY':'FWY','KNOLL':'KNL','KNL':'KNL'}
DIR = {'NORTH':'N','SOUTH':'S','EAST':'E','WEST':'W','N':'N','S':'S','E':'E','W':'W','NE':'NE','NW':'NW','SE':'SE','SW':'SW'}

def norm(addr):
    """Return (number, street-core-without-suffix, suffix) or None."""
    if not addr: return None
    a = addr.upper().split(',')[0]
    a = re.sub(r'[^A-Z0-9 ]', ' ', a)
    a = re.sub(r'\b(UNIT|APT|STE|SUITE|BLDG|#)\b.*$', '', a)
    t = a.split()
    if len(t) < 2 or not re.fullmatch(r'\d+[A-Z]?', t[0]): return None
    num = re.sub(r'[A-Z]$', '', t[0]).lstrip('0') or '0'
    rest = [DIR.get(x, x) if i == 0 or i == len(t[1:]) - 1 else x for i, x in enumerate(t[1:])]
    rest = [x for x in rest]
    suf = ''
    if len(rest) > 1 and rest[-1] in SUF: suf = SUF[rest[-1]]; rest = rest[:-1]
    if len(rest) > 1 and rest[0] in DIR: rest = rest[1:]
    if len(rest) > 1 and rest[-1] in DIR: rest = rest[:-1]
    rest = [re.sub(r'^(FM|CR|SH|US|IH|LOOP|STATE|COUNTY)$', lambda m: {'STATE':'SH','COUNTY':'CR'}.get(m.group(1), m.group(1)), x) for x in rest]
    core = ' '.join(rest)
    core = core.replace('HIGHWAY ', 'HWY ').replace('FARM TO MARKET ', 'FM ').replace('COUNTY ROAD ', 'CR ')
    return num, core, suf

def situs_index(con):
    rows = con.sql("select pid, addr, zip, in202, inp5 from props where addr is not null").fetchall()
    idx = {}
    for pid, addr, zipc, a, b in rows:
        n = norm(addr)
        if not n: continue
        idx.setdefault((n[0], n[1]), []).append((pid, n[2], zipc, addr, a, b))
    return idx

def match(idx, addr, zipc=None):
    """Unique match on number+core; disambiguate by suffix then zip. Returns (pid,rule,cands)."""
    n = norm(addr)
    if not n: return None, 'unparsable', []
    c = idx.get((n[0], n[1]), [])
    if not c: return None, 'no_match', []
    if len(set(x[0] for x in c)) == 1: return c[0][0], 'num_street_unique', c
    if n[2]:
        c2 = [x for x in c if x[1] == n[2]]
        if len(set(x[0] for x in c2)) == 1: return c2[0][0], 'num_street_suffix_unique', c2
        c = c2 or c
    if zipc:
        c3 = [x for x in c if x[2] == zipc]
        if len(set(x[0] for x in c3)) == 1: return c3[0][0], 'num_street_zip_unique', c3
    return None, 'ambiguous', c
