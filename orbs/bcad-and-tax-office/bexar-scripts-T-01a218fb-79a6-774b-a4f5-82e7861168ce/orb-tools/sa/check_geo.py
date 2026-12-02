"""Geometry precision for COMMER links: a link agrees when a COSA address point with the permit's house number
and bare street name (shared/cosa_pid.tsv) lies in the linked parcel. Links without any such point are
unjudgeable. Per basis: 300 judgeable links sampled with seed 188; the control swaps in a random BCAD property
in the same zip (owners.tsv). Links on permits in `exclude` (exports, #188) are skipped.
Usage: check_geo.py <sa-work-dir> <export-dir> <basis>=<links file> ... -> JSON"""
import collections, gzip, json, math, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, raw_key  # noqa: E402

w, x, specs = sys.argv[1], sys.argv[2], [a.split('=', 1) for a in sys.argv[3:]]
rows = {}
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l)
    rows[r['A/P #']] = (r['Res/Com'].strip(), bare_key(raw_key(r)))
pts = collections.defaultdict(set)
for l in open(f"{w}/shared/cosa_pid.tsv"):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
zipof, byzip = {}, collections.defaultdict(list)
for l in open(f"{w}/shared/owners.tsv"):
    pid, _, _, z = l.rstrip('\n').split('\t')
    zipof[pid] = z; byzip[z].append(pid)
exported, have = set(), set()
for f in ('links-c-nozip', 'links-a-nozip', 'links-e-highway', 'links-resid-a-zip', 'links-resid-c-otherzip',
          'links-resid-b', 'links-nonum-agree'):
    for l in gzip.open(f"{x}/{f}.jsonl.gz"):
        y = json.loads(l); exported.add(y['ap_number']); have.add(y['bcad_prop_id'])
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{w}/shared/{f}"):
        have.add(json.loads(l)['pid'])


def wilson(k, n):
    if not n:
        return None
    p, z = k / n, 1.96
    d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - m), 1), round(100 * (c + m), 1)]


out = {}
for basis, f in specs:
    want = basis.split('@')[0]
    L = []
    for l in open(f"{w}/{f}"):
        y = json.loads(l)
        if y['basis'] != want or rows.get(y['ap'], ('',))[0] != 'COMMER':
            continue
        if not basis.endswith('@base') and y['ap'] in exported:
            continue
        L.append(y)
    judge = []
    for y in L:
        t = rows[y['ap']][1].split(' ', 1)
        g = pts.get((t[0], t[1])) if len(t) == 2 else None
        if g:
            judge.append((y, g))
    rnd = random.Random(188)
    smp = rnd.sample(judge, min(300, len(judge)))
    agree = sum(y['pid'] in g for y, g in smp)
    ctl = 0
    for y, g in smp:
        pool = byzip.get(zipof.get(y['pid'], ''), [])
        ctl += bool(pool) and rnd.choice(pool) in g
    props = {y['pid'] for y in L}
    out[basis] = {"links": len(L), "properties": len(props), "new_properties": len(props - have),
                  "judgeable": len(judge), "unjudgeable_pct": round(100 * (1 - len(judge) / len(L)), 1) if L else None,
                  "sampled": len(smp), "agree": agree, "rate_pct": round(100 * agree / len(smp), 1) if smp else None,
                  "ci95": wilson(agree, len(smp)), "control_agree": ctl,
                  "control_pct": round(100 * ctl / len(smp), 1) if smp else None}
print(json.dumps(out, indent=1))
