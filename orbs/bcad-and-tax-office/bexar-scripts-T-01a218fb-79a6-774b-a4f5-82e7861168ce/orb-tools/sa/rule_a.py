"""Rule (a): COSA address points + point-in-parcel. For rows still unmatched after #188 and rule (c) no-zip,
take every COSA address point with the same bare key (house number + street name, no suffix/directionals),
locate each point in BCAD_Parcels (one streaming pass, grid index, even-odd ray casting over all rings),
and link when the points fall in exactly one property; when the permit has a zip, that property's parcel
zip must equal it (blank parcel zips are dropped).
Usage: rule_a.py <shared-dir> <cosa.jsonl> <parcels.jsonl> <exclude_links.jsonl> <out.jsonl>"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, inside, raw_key  # noqa: E402

sh, cosa, parcels, excl, out = sys.argv[1:6]
skip = {json.loads(l)['ap'] for l in open(excl) if json.loads(l)['basis'] == 'c:no-zip-bare'}
rows = collections.defaultdict(list)          # bare key -> [(ap, zip, applicant)]
for l in open(f"{sh}/unl.jsonl"):
    r = json.loads(l)
    if r['reason'] == 'unmatched' and r['A/P #'] not in skip:
        k = bare_key(raw_key(r))
        if k[:1].isdigit():
            rows[k].append((r['A/P #'], r['Zip'].strip(), r.get('applicant', '')))
pts = collections.defaultdict(set)            # bare key -> {(x, y)}
for l in open(cosa):
    a = json.loads(l)['attributes']
    if a.get('ExpiredDate') or a.get('HouseNumber') is None or a.get('XCoord') is None:
        continue
    k = bare_key(f"{a['HouseNumber']} {a['Name'] or ''}")
    if k in rows:
        pts[k].add((a['XCoord'], a['YCoord']))
CELL = 2000.0
grid = collections.defaultdict(list)
for k, s in pts.items():
    for p in s:
        grid[(int(p[0] // CELL), int(p[1] // CELL))].append(p)
where = collections.defaultdict(set)          # point -> {(pid, zip)}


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
                    where[p].add((str(pid), (f['attributes'].get('zip') or '').strip()))
c = collections.Counter()
with open(out, "w") as fh:
    for k, lst in rows.items():
        hits = set().union(*(where.get(p, set()) for p in pts.get(k, ())))
        for ap, z, app in lst:
            c['rows'] += 1
            if not pts.get(k):
                c['no_cosa_point'] += 1; continue
            if not hits:
                c['point_in_no_parcel'] += 1; continue
            h = {p for p, pz in hits if pz == z} if z else {p for p, _ in hits}
            if len(h) == 1:
                b = 'a:cosa-pip' if z else 'a:cosa-pip-nozip'
                c[b] += 1
                fh.write(json.dumps({"ap": ap, "pid": h.pop(), "basis": b, "applicant": app, "detail": None}) + "\n")
            else:
                c['zip_disagrees' if z and not h else 'multi_property'] += 1
print(json.dumps(c))
