"""Geometry bridge for SA legacy permits: permit number + street (+ ZIP) -> COSA address point(s) -> today's BCAD
parcel by point-in-parcel. Street canonicalization as the token rule: bare key (USPS normalized, suffix dropped),
highways canonicalized by road(), order-free token set. COSA street = PreDirection + Name + AbbrevType + PostDirection.
  geo:exact    token set of the full street (with directions) equals the COSA one
  geo:nodir    fallback when exact finds no point: directions dropped on both sides
Points of the key (unexpired) are located in BCAD_Parcels; when the permit has a ZIP only parcels with that ZIP
(BCAD_Parcels zip, else situs zip) count. Link when: exactly one parcel; the points behind it are one COSA street
(single-street guard, StreetNameID); the parcel is in current situs; its owner is not a common area / association.
Holdout: 10% (seed 188) of #188 address-matched permits (links_base) run through the same method must keep their
parcel (gate >= 98%). Pool: SA legacy rows 1998-2021 never linked by #188 and not exported (unl.jsonl, any reason,
with a house number); bucketed by reason, by earlier-rule status and, for never-linked unmatched rows, by cause.
Usage: geo.py <sa-work> <export-dir> <situs.tsv> <cosa-address.jsonl> <bcad-parcels.jsonl> <group pids.txt> <out>"""
import collections, glob, gzip, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import DIRS, bare_key, inside, raw_key, road  # noqa: E402

w, x, situs, cosaf, parf, havef, od = sys.argv[1:8]
have = set(open(havef).read().split())
COMMON = re.compile(r"\b(HOMEOWNERS?|HOA|ASSOCIATION|ASSN|ASSOC|COMMON|POA|OWNERS ASSN|CO-OWNERS|CONDOMINIUM|COUNCIL OF)\b")


def toks(street, nodir=False):
    s = road(street) or street
    t = s.split()
    if nodir:
        t = [v for v in t if v not in DIRS]
    return frozenset(t)


def pkey(num, street, nodir=False):
    return (num.lstrip('0'), toks(street, nodir))


# situs: current pids, pid zip, streets per zip (for causes)
cur, pzip = set(), {}
streets = collections.defaultdict(lambda: collections.defaultdict(set))
propn = collections.Counter()
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    cur.add(pid); pzip.setdefault(pid, z)
    t = bare_key(k).split(' ', 1)
    if len(t) == 2 and t[0].isdigit():
        streets[z][t[1]].add(int(t[0])); propn[(z, bare_key(k))] += 1
street_cty = collections.defaultdict(set)
for z, d in streets.items():
    for s in d:
        street_cty[s].add(z)

# done / exported / earlier rule links
exported = set()
for f in glob.glob(f"{x}/links-*.jsonl.gz"):
    for l in gzip.open(f):
        exported.add(json.loads(l)['ap_number'])
base = {}
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{w}/shared/{f}"):
        y = json.loads(l); base[y['ap']] = y['pid']
earlier = set()
for f in glob.glob(f"{w}/links_*.jsonl"):
    for l in open(f):
        earlier.add(json.loads(l)['ap'])


def street_of(r):
    k = bare_key(raw_key(r)); t = k.split(' ', 1)
    return (t[0], t[1], k) if len(t) == 2 and t[0][:1].isdigit() else None


pool = []
for l in open(f"{w}/shared/unl.jsonl"):
    r = json.loads(l)
    ap = r['A/P #']
    if ap in exported or ap in base or not ('1998' <= r['Iss. Date'][-4:] <= '2021'):
        continue
    s = street_of(r)
    if not s:
        continue
    pool.append((ap, s, r['Zip'].strip(), r['reason'], ap in earlier, (r['Str Name'] + ' ' + r['Loc']).upper()))
rnd = random.Random(188)
bk = sorted(base)
hsamp = set(rnd.sample(bk, len(bk) // 10))
hold = []
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l)
    if r['A/P #'] in hsamp:
        s = street_of(r)
        if s:
            hold.append((r['A/P #'], s, r['Zip'].strip()))
need = set()
for ap, s, *_ in pool + [(a, s, z) for a, s, z in hold]:
    need.add(pkey(s[0], s[1])); need.add(pkey(s[0], s[1], True))

# COSA points for the needed keys
pts = collections.defaultdict(list)       # key -> [(x, y, street id)]
for l in open(cosaf):
    a = json.loads(l)['attributes']
    if a.get('ExpiredDate') or a.get('HouseNumber') is None or a.get('XCoord') is None:
        continue
    full = ' '.join(str(a.get(f)) for f in ('PreDirection', 'Name', 'AbbrevType', 'PostDirection') if a.get(f))
    num = str(a['HouseNumber'])
    t = bare_key(f"{num} {full}").split(' ', 1)
    if len(t) != 2:
        continue
    p = (round(a['XCoord'], 1), round(a['YCoord'], 1), a.get('StreetNameID'))
    for k in (pkey(num, t[1]), pkey(num, t[1], True)):
        if k in need:
            pts[k].append(p)
CELL = 2000.0
grid = collections.defaultdict(set)
for L in pts.values():
    for p in L:
        grid[(int(p[0] // CELL), int(p[1] // CELL))].add(p[:2])
where = collections.defaultdict(set)
owner = {}
for l in open(parf):
    f = json.loads(l)
    at = f['attributes']; pid, rings = at['PropID'], (f.get('geometry') or {}).get('rings')
    if not rings or pid is None or pid < 0:
        continue
    pid = str(pid)
    xs = [q[0] for rr in rings for q in rr]; ys = [q[1] for rr in rings for q in rr]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    hit = False
    for gx in range(int(x0 // CELL), int(x1 // CELL) + 1):
        for gy in range(int(y0 // CELL), int(y1 // CELL) + 1):
            for q in grid.get((gx, gy), ()):
                if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and inside(q[0], q[1], rings):
                    where[q].add(pid); hit = True
    if hit:
        owner[pid] = ((at.get('Owner_Name') or '').upper(), (at.get('zip') or '').strip() or pzip.get(pid, ''))


def locate(num, street, z):
    for basis, nodir in (('geo:exact', False), ('geo:nodir', True)):
        P = pts.get(pkey(num, street, nodir))
        if not P:
            continue
        par = collections.defaultdict(set)
        for xx, yy, sid in P:
            for pid in where.get((xx, yy), ()):
                if not z or owner[pid][1] == z:
                    par[pid].add(sid)
        if not par:
            return None, f'{basis}:no_parcel_in_zip'
        if len(par) != 1:
            return None, f'{basis}:multi_parcel'
        pid, sids = next(iter(par.items()))
        if len(sids) != 1:
            return None, f'{basis}:multi_street'
        if pid not in cur:
            return None, f'{basis}:not_current'
        if COMMON.search(owner[pid][0]):
            return None, f'{basis}:common_area'
        return pid, basis
    return None, 'no_cosa_point'


res = {}
c = collections.Counter(); same = diff = 0
for ap, s, z in hold:
    pid, why = locate(s[0], s[1], z)
    if pid:
        same += pid == base[ap]; diff += pid != base[ap]
    c[why] += 1
c2 = collections.Counter(); s2 = d2 = 0
for ap, s, z in hold:
    pid, why = locate(s[0], s[1], '')
    if pid:
        s2 += pid == base[ap]; d2 += pid != base[ap]
res['holdout_zip_ignored'] = {"linked": s2 + d2, "same": s2, "different": d2,
                              "pct_same": round(100 * s2 / (s2 + d2), 2) if s2 + d2 else None}
res['holdout'] = {"sampled": len(hold), "linked": same + diff, "same": same, "different": diff,
                  "pct_same": round(100 * same / (same + diff), 2) if same + diff else None, "outcomes": dict(c)}


def cause(s, z, u):
    num, st, k = s
    if road(st):
        return 'highway'
    if not z:
        return 'no_zip'
    if st in streets[z]:
        if propn[(z, k)] > 1:
            return 'ambiguous'
        ns = streets[z][st]; n = int(num) if num.isdigit() else -1
        return ('number_in_range_not_in_situs' if min(ns) <= n <= max(ns) else 'number_out_of_range') + u
    return ('street_missing_in_zip' if street_cty.get(st) else 'street_missing_countywide') + u


UNITRE = re.compile(r'\b(APT|STE|SUITE|UNIT|BLDG|#)\b|#')
buckets = collections.defaultdict(lambda: collections.Counter())
fpb = collections.defaultdict(set)
links = []
for ap, s, z, reason, er, txt in pool:
    if reason != 'unmatched':
        b = 'ambiguous_in_188'
    elif er:
        b = 'earlier_rule_rejected'
    else:
        b = 'never_linked:' + cause(s, z, '+unit' if UNITRE.search(txt) else '')
    pid, why = locate(s[0], s[1], z)
    buckets[b]['rows'] += 1
    if pid:
        buckets[b]['linked'] += 1
        fp = pid not in have
        buckets[b]['first_permit_links'] += fp
        if fp:
            fpb[b].add(pid)
        links.append({"ap": ap, "pid": pid, "basis": why, "key": s[2], "zip": z, "bucket": b, "first_permit": fp})
    else:
        buckets[b]['miss:' + why] += 1
os.makedirs(od, exist_ok=True)
with open(f"{od}/links.jsonl", 'w') as fh:
    for y in links:
        fh.write(json.dumps(y) + "\n")
allfp = {y['pid'] for y in links if y['first_permit']}
res['pool_rows'] = len(pool)
res['links'] = len(links); res['link_properties'] = len({y['pid'] for y in links})
res['first_permit_properties'] = len(allfp)
res['by_basis'] = dict(collections.Counter(y['basis'] for y in links))
res['buckets'] = {b: dict(v, first_permit_properties=len(fpb[b])) for b, v in sorted(buckets.items(), key=lambda t: -t[1]['rows'])}
json.dump(res, open(f"{od}/result.json", 'w'), indent=1)
print(json.dumps(res, indent=1))
