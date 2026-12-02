#!/usr/bin/env python3
"""Address -> BCAD situs match. import: load_situs(), match(addr, zip) -> list of (parcel_id, situs_city)."""
import csv, gzip, re, collections
SUF = {'ST','STREET','RD','ROAD','DR','DRIVE','AVE','AV','AVENUE','BLVD','LN','LANE','CT','COURT','CIR','CIRCLE','PKWY','HWY','TRL','TRAIL','WAY','PL','PLACE','LOOP','PASS','RUN','XING','CV','PATH','TER','SQ','BND','BEND','PT'}
DIR = {'N','S','E','W','NE','NW','SE','SW','NORTH','SOUTH','EAST','WEST'}
def key(addr):
    a = re.sub(r'[^A-Z0-9 ]', ' ', (addr or '').upper())
    a = re.split(r'\b(STE|SUITE|UNIT|BLDG|APT)\b', a)[0]
    t = a.split()
    if not t or not re.fullmatch(r'\d+', t[0]): return None
    num = t[0]; rest = [x for x in t[1:] if x not in DIR and x not in SUF]
    rest = [x for x in rest if not re.fullmatch(r'\d+[A-Z]?', x) or len(rest) == 1] if rest else rest
    if not rest: return None
    return num, ' '.join(rest)
def load_situs(path='/Users/utkuozdil/bexar-data/permits-issuers2-tools/situs.csv.gz'):
    byzip = collections.defaultdict(list); byall = collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(path, 'rt')):
        ua = r['unnormalized_address']; parts = [p.strip() for p in ua.split(',')]
        k = key(parts[0]);
        if not k: continue
        city = parts[1] if len(parts) >= 3 else ''
        v = (r['parcel_identifier'], city)
        byzip[(k, r['postal_code'][:5])].append(v); byall[k].append(v)
    return byzip, byall
def match(idx, addr, zip5=None):
    byzip, byall = idx; k = key(addr)
    if not k: return []
    if zip5 and (k, zip5[:5]) in byzip: return byzip[(k, zip5[:5])]
    v = byall.get(k, [])
    return v if len({c for _, c in v}) == 1 else []   # unambiguous across county only
