"""Independent check of the open-data X/Y: for baseline-proxy permits (address-linked by the #188 rules, not in
BuildSA's unlinked file), locate their X/Y in BCAD parcels like buildsa_xy.py and report how often the unique
parcel equals the address-linked property, by class. Usage: xy_vs_base.py <work> <bcad-parcels.jsonl> <csv>..."""
import collections, csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import inside
from pyproj import Transformer
w, parcels, csvs = sys.argv[1], sys.argv[2], sys.argv[3:]
T = Transformer.from_crs(4326, 2278, always_xy=True)
base = {}
for l in open(f"{w}/base_links.jsonl"):
    y = json.loads(l); base[y['ap']] = (y['pid'], y['rc'])
pts = collections.defaultdict(set)
for f in csvs:
    for r in csv.DictReader(open(f, newline='', encoding='utf-8-sig', errors='replace')):
        ap = r['PERMIT #'].strip()
        if ap not in base: continue
        try: x, y = float(r['X_COORD']), float(r['Y_COORD'])
        except ValueError: continue
        if -100 < x < -97 and 28 < y < 31: x, y = T.transform(x, y)
        elif not (1.9e6 < x < 2.4e6 and 13.4e6 < y < 14.0e6): continue
        pts[ap].add((round(x, 1), round(y, 1)))
CELL = 2000.0; grid = collections.defaultdict(list)
for s in pts.values():
    for p in s: grid[(int(p[0] // CELL), int(p[1] // CELL))].append(p)
where = collections.defaultdict(set)
for l in open(parcels):
    f = json.loads(l); pid, rings = f['attributes']['PropID'], (f.get('geometry') or {}).get('rings')
    if not rings or pid is None or pid < 0: continue
    xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
    for gx in range(int(min(xs) // CELL), int(max(xs) // CELL) + 1):
        for gy in range(int(min(ys) // CELL), int(max(ys) // CELL) + 1):
            for p in grid.get((gx, gy), ()):
                if min(xs) <= p[0] <= max(xs) and min(ys) <= p[1] <= max(ys) and inside(p[0], p[1], rings):
                    where[p].add(str(pid))
c = collections.Counter()
for ap, s in pts.items():
    if any(not where.get(p) for p in s): continue
    h = set().union(*(where[p] for p in s))
    if len(h) != 1: continue
    pid, rc = base[ap]
    for k in (rc, 'ALL'):
        c[(k, 'n')] += 1; c[(k, 'agree')] += h.pop() == pid if k == 'ALL' else next(iter(h)) == pid
out = {k: {"xy_linked": c[(k, 'n')], "same_as_address_link": c[(k, 'agree')],
           "pct": round(100 * c[(k, 'agree')] / c[(k, 'n')], 2)} for k in ('ALL', 'RESID', 'COMMER', 'TRADE') if c[(k, 'n')]}
print(json.dumps({"baseline_permits": len(base), "with_xy": len(pts), "by_class": out}, indent=1))
