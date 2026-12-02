"""Place every live COSA address point in BCAD_Parcels (one streaming pass, grid index).
Writes <bare street name> \t <house number> \t <pid> \t <parcel zip> per point that lands in a parcel.
Usage: pip_all.py <cosa.jsonl> <parcels.jsonl> <out.tsv>"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, inside  # noqa: E402

cosa, parcels, out = sys.argv[1:4]
CELL = 1000.0
grid = collections.defaultdict(list)
for l in open(cosa):
    a = json.loads(l)['attributes']
    if a.get('ExpiredDate') or a.get('HouseNumber') is None or a.get('XCoord') is None:
        continue
    k = bare_key(f"{a['HouseNumber']} {a['Name'] or ''}").split(' ', 1)
    if len(k) == 2:
        grid[(int(a['XCoord'] // CELL), int(a['YCoord'] // CELL))].append((a['XCoord'], a['YCoord'], k[1], a['HouseNumber']))
n = 0
with open(out, 'w') as fh:
    for l in open(parcels):
        f = json.loads(l)
        pid, rings = f['attributes']['PropID'], (f.get('geometry') or {}).get('rings')
        if not rings or pid is None or pid < 0:
            continue
        z = (f['attributes'].get('zip') or '').strip()
        xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        for gx in range(int(x0 // CELL), int(x1 // CELL) + 1):
            for gy in range(int(y0 // CELL), int(y1 // CELL) + 1):
                for x, y, name, num in grid.get((gx, gy), ()):
                    if x0 <= x <= x1 and y0 <= y <= y1 and inside(x, y, rings):
                        fh.write(f"{name}\t{num}\t{pid}\t{z}\n"); n += 1
print(json.dumps({"points_in_parcels": n}))
