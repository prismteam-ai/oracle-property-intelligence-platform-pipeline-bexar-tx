# First-permit estimate for a permit-row CSV: match address (+zip list) to situs, attribute jurisdiction, exclude parcels
# with a published permit and parcels already counted by attribute.py sources. usage: match_rows.py rows.csv addrcol zip1,zip2 [CITYFILTER]
import sys, io, contextlib, runpy, csv, collections
f, col, zips = sys.argv[1], sys.argv[2], sys.argv[3].split(',')
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path('/Users/utkuozdil/bexar-data/permits-issuers2-tools/attribute.py')
idx, match, J, have, p2c, prior = g['idx'], g['match'], g['J'], g['have'], g['p2c'], g['union']
rows = list(csv.DictReader(open(f))); hit = set(); unmatched = []
for r in rows:
    a = r[col]; m = []
    for z in zips:
        m = match(idx, a, z)
        if m: break
    if not m: m = match(idx, a, None)
    if m: hit.add(m[0][0])
    else: unmatched.append(a)
new = {p for p in hit if p2c.get(p) not in have and J(p) != 'SAN ANTONIO'}
print('rows', len(rows), 'matched rows', len(rows) - len(unmatched), 'distinct parcels', len(hit))
print('by juris (matched)', dict(collections.Counter(J(p) for p in hit)))
print('new first-permit parcels', len(new), 'not already counted by prior sources', len(new - prior))
print('unmatched sample', unmatched[:15])
