"""ETJ test: locate every San Antonio open-data permit with X/Y (EPSG:2278 kept, lon/lat converted) in BCAD
parcels; for permits whose point lies in exactly one parcel, report by the parcel's taxing city
(unincorporated / San Antonio / suburb) how many permits and properties, and how many properties are not in
#199's permit group (first-permit). Precision: COSA address point for the permit's house number + bare street
lies in the linked parcel (300 sample, seed 188, random same-zip control).
Writes <out>/etj_links.jsonl {ap, pid, type, date, area}.
Usage: etj_xy.py <out-dir> <all.tsv> <permit_pids_199.txt> <bcad-parcels.jsonl> <cosa_pid.tsv> <owners.tsv> <csv>..."""
import collections, csv, json, math, os, random, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key, inside  # noqa: E402
from pyproj import Transformer  # noqa: E402

od, allf, havef, parcels, cosap, ownf, csvs = *sys.argv[1:7], sys.argv[7:]
T = Transformer.from_crs(4326, 2278, always_xy=True)
city = {}
for l in open(allf):
    f = l.rstrip('\n').split('\t')
    if len(f) >= 7:
        c = f[6]
        city[f[0]] = 'SAN ANTONIO' if c == 'CITY OF SAN ANTONIO' else ('SUBURB' if c else 'UNINCORPORATED')
have = set(open(havef).read().split())
rows = {}
ADDR = re.compile(r"^\s*([^,]*?)\s*,")
for f in csvs:
    for r in csv.DictReader(open(f, newline='', encoding='utf-8-sig', errors='replace')):
        ap = r['PERMIT #'].strip()
        if ap in rows:
            continue
        try:
            x, y = float(r['X_COORD']), float(r['Y_COORD'])
        except ValueError:
            continue
        if -100 < x < -97 and 28 < y < 31:
            x, y = T.transform(x, y)
        elif not (1.9e6 < x < 2.4e6 and 13.4e6 < y < 14.0e6):
            continue
        m = ADDR.match(r['ADDRESS'] or '')
        rows[ap] = ((round(x, 1), round(y, 1)), r['PERMIT TYPE'], r['DATE ISSUED'][:10],
                    bare_key(re.sub(r'\s+BEXAR COUNTY$', '', m.group(1).upper())) if m else '')
CELL = 2000.0
grid = collections.defaultdict(list)
for ap, (p, *_) in rows.items():
    grid[(int(p[0] // CELL), int(p[1] // CELL))].append(p)
where = collections.defaultdict(set)
for l in open(parcels):
    f = json.loads(l)
    pid, rings = f['attributes']['PropID'], (f.get('geometry') or {}).get('rings')
    if not rings or pid is None or pid < 0:
        continue
    xs = [q[0] for r in rings for q in r]; ys = [q[1] for r in rings for q in r]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for gx in range(int(x0 // CELL), int(x1 // CELL) + 1):
        for gy in range(int(y0 // CELL), int(y1 // CELL) + 1):
            for q in grid.get((gx, gy), ()):
                if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and inside(q[0], q[1], rings):
                    where[q].add(str(pid))
pts = collections.defaultdict(set)
for l in open(cosap):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
zipof, byzip = {}, collections.defaultdict(list)
for l in open(ownf):
    pid, _, _, z = l.rstrip('\n').split('\t')
    zipof[pid] = z; byzip[z].append(pid)
c = collections.Counter()
props = collections.defaultdict(set); newp = collections.defaultdict(set)
types = collections.defaultdict(collections.Counter); years = collections.defaultdict(collections.Counter)
judge = collections.defaultdict(list)
os.makedirs(od, exist_ok=True)
with open(f"{od}/etj_links.jsonl", 'w') as fh:
    for ap, (p, typ, d, bk) in rows.items():
        h = where.get(p, set())
        if len(h) != 1:
            c['no_or_multi_parcel'] += 1; continue
        pid = next(iter(h)); a = city.get(pid, 'NOT_IN_BCAD_CAPTURE')
        c[f'links:{a}'] += 1; props[a].add(pid)
        if pid not in have:
            newp[a].add(pid); types[a][typ] += 1; years[a][d[:4]] += 1
        t = bk.split(' ', 1)
        g = pts.get((t[0], t[1])) if len(t) == 2 else None
        if g:
            judge[a].append((pid, g))
        fh.write(json.dumps({"ap": ap, "pid": pid, "type": typ, "date": d, "area": a}) + "\n")


def wilson(k, n):
    p, z = k / n, 1.96
    dd = 1 + z * z / n; cc = (p + z * z / (2 * n)) / dd; m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / dd
    return [round(100 * (cc - m), 1), round(100 * (cc + m), 1)]


out = {"permits_with_xy": len(rows), "counts": dict(c), "areas": {}}
for a in props:
    rnd = random.Random(188)
    smp = rnd.sample(judge[a], min(300, len(judge[a])))
    k = sum(pid in g for pid, g in smp)
    ctl = sum(bool(byzip.get(zipof.get(pid, ''))) and rnd.choice(byzip[zipof[pid]]) in g for pid, g in smp)
    out["areas"][a] = {"properties": len(props[a]), "first_permit_properties": len(newp[a]),
                       "judgeable": len(judge[a]), "sampled": len(smp),
                       "geometry_pct": round(100 * k / len(smp), 1) if smp else None,
                       "ci95": wilson(k, len(smp)) if smp else None,
                       "control_pct": round(100 * ctl / len(smp), 1) if smp else None,
                       "first_permit_types": types[a].most_common(8), "first_permit_years": sorted(years[a].items())}
print(json.dumps(out, indent=1))
