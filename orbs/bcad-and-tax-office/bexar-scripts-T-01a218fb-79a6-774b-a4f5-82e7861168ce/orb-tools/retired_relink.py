"""Retired/split BCAD IDs (Wake #201 / Hillsborough #178 method): permits whose source parcel ID is not a current
BCAD property (not in current County situs), relinked only when address and point agree on ONE current parcel.
  demo:   DemolitionLocations/1 PropID; point = row X/Y (EPSG:2278) in current BCAD_Parcels; address = STNO+STNAME
          bare key equals that parcel's situs bare key.
  legacy: SA legacy Parcel (COSA ParcelKey -> BCADParcelID); address = number + street parsed from Loc (rule l);
          point = COSA address points for that number+bare street, all inside exactly one parcel (cosa_pid.tsv),
          and that parcel's situs bare key equals the address.
Writes <out>/relinks.jsonl and prints counts; first-permit = new parcel not in #199's permit group.
Usage: retired_relink.py <out> <situs.tsv> <bcad-parcels.jsonl> <cosa_pid.tsv> <cosa-parcelkey.jsonl>
       <demo rows.jsonl> <rows_full.jsonl> <links_l.jsonl> <permit_pids_199.txt>"""
import collections, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key, inside  # noqa: E402

od, situs, parcels, cosap, pkf, demof, rowsf, llf, havef = sys.argv[1:10]
have = set(open(havef).read().split())
sk = collections.defaultdict(set)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    sk[pid].add(bare_key(k))
cur = set(sk)
pts = collections.defaultdict(set)
for l in open(cosap):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
pk = {}
for l in open(pkf):
    a = json.loads(l)
    if a.get('BCADParcelID'):
        pk[str(a['ParcelKey'])] = str(a['BCADParcelID'])
c = collections.Counter()
cand = []                                              # (source, ap, old_pid, bare address, point or None, extra)
for l in open(demof):
    a = json.loads(l)['attributes']
    pid = str(a.get('PropID') or '').strip()
    if not pid or pid in ('0', '-1'):
        continue
    if pid in cur:
        continue
    c['demo:retired_id'] += 1
    cand.append(('demo', str(a['APNO']).strip(), pid, bare_key(f"{a.get('STNO') or ''} {a.get('STNAME') or ''}".strip()),
                 (a.get('X'), a.get('Y')), {"old_geo": (a.get('AcctNumb') or '').strip(), "old_legal": (a.get('LglDesc') or '').strip()}))
import glob, gzip
exported = {json.loads(l)['ap_number'] for f in glob.glob('/home/user/workspace/sa-unmatched/export/links-*.jsonl.gz') for l in gzip.open(f)}
loc = {}
for l in open(llf):
    y = json.loads(l)
    if y['detail'].get('loc'):
        loc[y['ap']] = ' '.join(y['detail']['loc'])
for l in open(rowsf):
    r = json.loads(l)
    p = (r.get('Parcel') or '').strip()
    if not p:
        continue
    if r['A/P #'] in exported:
        continue
    old = pk.get(p)
    if old and old in cur:
        continue
    c['legacy:retired_cosa_parcelkey' if not old else 'legacy:retired_bcad_id'] += 1
    old = old or f"cosa:{p}"
    cand.append(('legacy', r['A/P #'], old, bare_key(loc.get(r['A/P #'], '')), None, {"parcelkey": p, "loc": r['Loc'].strip()[:60]}))
CELL = 2000.0
grid = collections.defaultdict(list)
for t in cand:
    if t[4] and t[4][0]:
        grid[(int(t[4][0] // CELL), int(t[4][1] // CELL))].append(t[4])
where = collections.defaultdict(set)
for l in open(parcels):
    f = json.loads(l)
    pid, rings = f['attributes']['PropID'], (f.get('geometry') or {}).get('rings')
    if not rings or pid is None or pid < 0:
        continue
    xs = [q[0] for rr in rings for q in rr]; ys = [q[1] for rr in rings for q in rr]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for gx in range(int(x0 // CELL), int(x1 // CELL) + 1):
        for gy in range(int(y0 // CELL), int(y1 // CELL) + 1):
            for q in grid.get((gx, gy), ()):
                if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and inside(q[0], q[1], rings):
                    where[q].add(str(pid))
os.makedirs(od, exist_ok=True)
newp, allp = collections.defaultdict(set), collections.defaultdict(set)
with open(f"{od}/relinks.jsonl", 'w') as fh:
    for src, ap, old, addr, pt, ex in cand:
        t = tuple(addr.split(' ', 1))
        if len(t) != 2 or not addr[:1].isdigit():
            c[f'{src}:no_address'] += 1; continue
        hit = where.get(pt, set()) if pt else pts.get(t, set())
        if len(hit) != 1:
            c[f'{src}:point_{"none" if not hit else "multi"}'] += 1; continue
        new = next(iter(hit))
        if new not in cur or addr not in sk[new]:
            c[f'{src}:address_disagrees'] += 1; continue
        c[f'{src}:agree'] += 1; allp[src].add(new)
        if new not in have:
            newp[src].add(new)
        fh.write(json.dumps({"source": src, "ap": ap, "old_pid": old, "new_pid": new, "address": addr,
                             "first_permit": new not in have, **ex}) + "\n")
out = {"counts": dict(sorted(c.items())),
       "agree_properties": {s: len(v) for s, v in allp.items()},
       "first_permit_properties": {s: len(v) for s, v in newp.items()},
       "first_permit_properties_union": len(set().union(*newp.values())) if newp else 0}
print(json.dumps(out, indent=1))
