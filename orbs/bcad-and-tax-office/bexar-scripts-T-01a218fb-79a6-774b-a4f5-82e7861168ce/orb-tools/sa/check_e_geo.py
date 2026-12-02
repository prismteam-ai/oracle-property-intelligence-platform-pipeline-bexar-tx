"""Independent geometry check of rule (e): for each e:highway link, find COSA address points whose
(house number, road id) equals the permit's (COSA has no zip), place them in BCAD_Parcels, and ask
whether the linked property's parcel contains one of them. Seed-188 sample of 300 links, plus a control
that swaps in a random other e-linked property in the same zip.
Usage: check_e_geo.py <links_e.jsonl> <cosa.jsonl> <parcels.jsonl> <owners.tsv>"""
import collections, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import inside, road  # noqa: E402

le, cosa, parcels, owners = sys.argv[1:5]
L = [json.loads(l) for l in open(le)]
zipof = {}
for l in open(owners):
    pid, _, _, z = l.rstrip('\n').split('\t')
    zipof[pid] = z
rnd = random.Random(188)
smp = rnd.sample(L, min(300, len(L)))
byzip = collections.defaultdict(list)
for x in {x['pid'] for x in L}:
    byzip[zipof.get(x, '')].append(x)
ctrl = {}
for x in smp:
    pool = [p for p in byzip[zipof.get(x['pid'], '')] if p != x['pid']]
    ctrl[x['ap']] = rnd.choice(pool) if pool else None
want = {}
for x in smp:
    want.setdefault(tuple(x['detail']), set())
pts = collections.defaultdict(set)
for l in open(cosa):
    a = json.loads(l)['attributes']
    if a.get('HouseNumber') is None or a.get('XCoord') is None:
        continue
    name = ' '.join(s for s in (a.get('PreDirection'), a.get('Name'), a.get('AbbrevType'), a.get('PostDirection')) if s)
    k = (str(a['HouseNumber']), road(name))
    if k in want:
        pts[k].add((a['XCoord'], a['YCoord']))
CELL = 2000.0
grid = collections.defaultdict(list)
for k, s in pts.items():
    for p in s:
        grid[(int(p[0] // CELL), int(p[1] // CELL))].append(p)
where = collections.defaultdict(set)
for l in open(parcels):
    f = json.loads(l)
    pid, rings = f['attributes']['PropID'], (f.get('geometry') or {}).get('rings')
    if not rings or pid is None or pid < 0:
        continue
    xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for gx in range(int(x0 // CELL), int(x1 // CELL) + 1):
        for gy in range(int(y0 // CELL), int(y1 // CELL) + 1):
            for p in grid.get((gx, gy), ()):
                if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and inside(p[0], p[1], rings):
                    where[p].add(str(pid))
c = collections.Counter()
for x in smp:
    k = tuple(x['detail'])
    hit = set().union(*(where.get(p, set()) for p in pts.get(k, ())))
    if not hit:
        c['no_cosa_point_in_a_parcel'] += 1
        continue
    c['checkable'] += 1
    c['agree'] += x['pid'] in hit
    c['control_agree'] += ctrl[x['ap']] in hit
c['sampled'] = len(smp)
print(json.dumps(c))
