"""Rule opendata-xy: join BuildSA 2a unlinked permits (all unlink reasons) to San Antonio open data
"building-permits" CSVs by PERMIT #, take every X_COORD/Y_COORD point for the permit (lon/lat rows converted
from EPSG:4326 to EPSG:2278, Texas South Central US ft, the CRS of BCAD_Parcels and COSA_Address; rows already
in 2278 kept; blank/zero/out-of-range dropped), and link when all points lie in exactly one BCAD parcel.
CRS check: median distance from the point to the COSA address point(s) of the permit's house number + bare
street (cosa_pid.tsv names, cosa-address.jsonl coordinates) per source CRS.
Also writes <work>/shared/applicants.json (PRIMARY CONTACT -> number of permits, for precision.py) and
<work>/shared/contacts.json (joined permit -> its first PRIMARY CONTACT).
Usage: buildsa_xy.py <work> <cosa-address.jsonl> <bcad-parcels.jsonl> <out-links.jsonl> <csv> ...  (run with pyproj)"""
import collections, csv, json, os, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, inside, raw_key  # noqa: E402
from pyproj import Transformer  # noqa: E402

w, cosa, parcels, out, csvs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
T = Transformer.from_crs(4326, 2278, always_xy=True)
rows = {}
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l)
    rows[r['A/P #']] = r
c = collections.Counter()
pts = collections.defaultdict(set)              # ap -> {(x, y, crs)}
contact, apps, seen = {}, collections.Counter(), set()
for f in csvs:
    for r in csv.DictReader(open(f, newline='', encoding='utf-8', errors='replace')):
        ap, who = r['PERMIT #'].strip(), (r['PRIMARY CONTACT'] or '').strip()
        if (ap, who) not in seen:
            seen.add((ap, who)); apps[who] += 1
        if ap not in rows:
            continue
        c['opendata_rows_joined'] += 1
        contact.setdefault(ap, who)
        try:
            x, y = float(r['X_COORD']), float(r['Y_COORD'])
        except ValueError:
            c['xy_blank'] += 1; continue
        if -100 < x < -97 and 28 < y < 31:
            (x, y), crs = T.transform(x, y), '4326'
        elif 1.9e6 < x < 2.4e6 and 13.4e6 < y < 14.0e6:
            crs = '2278'
        else:
            c['xy_out_of_range'] += 1; continue
        pts[ap].add((round(x, 1), round(y, 1), crs))
json.dump(apps, open(f"{w}/shared/applicants.json", "w"))
json.dump(contact, open(f"{w}/shared/contacts.json", "w"))
c['permits_joined'] = len(contact); c['permits_with_xy'] = len(pts)

# CRS check against COSA address points
want = collections.defaultdict(list)
for ap in pts:
    k = bare_key(raw_key(rows[ap]))
    if k[:1].isdigit():
        want[k].append(ap)
cpt = collections.defaultdict(list)
for l in open(cosa):
    a = json.loads(l)['attributes']
    if a.get('ExpiredDate') or a.get('HouseNumber') is None or a.get('XCoord') is None:
        continue
    k = bare_key(f"{a['HouseNumber']} {a['Name'] or ''}")
    if k in want:
        cpt[k].append((a['XCoord'], a['YCoord']))
dist = collections.defaultdict(list)
for k, aps in want.items():
    for ap in aps:
        for x, y, crs in pts[ap]:
            if cpt.get(k):
                dist[crs].append(min(((x - u) ** 2 + (y - v) ** 2) ** .5 for u, v in cpt[k]))
crs_check = {crs: {"n": len(d), "median_ft": round(statistics.median(d), 1),
                   "within_100ft_pct": round(100 * sum(v <= 100 for v in d) / len(d), 1)} for crs, d in dist.items()}

CELL = 2000.0
grid = collections.defaultdict(list)
for ap, s in pts.items():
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
with open(out, "w") as fh:
    for ap, s in pts.items():
        if any(not where.get(p) for p in s):
            c['point_in_no_parcel'] += 1; continue
        h = set().union(*(where[p] for p in s))
        if len(h) != 1:
            c['multi_property'] += 1; continue
        pid = h.pop()
        r = rows[ap]
        c['x:opendata-xy'] += 1; c[f"x:by_reason:{r['reason']}"] += 1
        cands = [str(v) for v in (r.get('cands') or [])]
        if cands:
            c['x:has_candidates'] += 1; c['x:pid_in_candidates'] += pid in cands
        fh.write(json.dumps({"ap": ap, "pid": pid, "basis": "x:opendata-xy", "applicant": contact.get(ap, ''),
                             "detail": {"crs": sorted({p[2] for p in s}), "points": len(s)}}) + "\n")
print(json.dumps({"counts": dict(sorted(c.items())), "crs_check": crs_check}, indent=1))
