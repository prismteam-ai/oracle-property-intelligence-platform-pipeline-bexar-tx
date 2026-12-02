"""BuildSA 2a: make the rule links disjoint in the approved order, check each rule's precision against the
BuildSA rules 1+2 proxy baseline (base_links.jsonl from buildsa_baseline.py), and export the passing rules.
Order (first wins; a permit two rules link to different properties is dropped):
  0 opendata-xy (any unlink reason)  1 c-nozip  2 a-nozip  3 e-highway  (any class, unmatched rows)
  4 resid-a-zip  5 resid-c-otherzip  6 resid-b  (RESID)   7 nonum-agree: not applicable (no Parcel/Loc columns)
  8 commer-c-otherzip  9 commer-b  (COMMER)
  extra, reported but not exported: trade-a-zip, trade-c-otherzip, trade-b (record types neither RESID nor COMMER)
Geometry: agrees when a COSA address point with the permit's house number + bare street name lies in the linked
parcel (cosa_pid.tsv); links without such a point are unjudgeable. Owner (RESID links only, vs the RESID baseline): the #188 method on the open-data
PRIMARY CONTACT (contact on <= 3 permits, no contractor words, surname held by 1-3 person owners in the linked
property's zip; agrees when the owner surname equals it). Each: 300 sampled, seed 188, control = random BCAD
property in the linked property's zip. Comparison baseline: same class (all classes for class-free rules).
Pass: >= 30 geometry links sampled and the geometry ci95 overlaps the baseline's; and when the owner check has >= 30 sampled, its ci95 overlaps the
baseline's too (required for rules marked circular, whose geometry test is how they link or are geocoded).
First-permit properties: not in links_base + links_188new + SA legacy exports + the baseline proxy.
Usage: buildsa_rules.py <work> <sa-work> <legacy-export-dir> <out-dir>"""
import collections, glob, gzip, json, math, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, raw_key, surname  # noqa: E402

w, sa, lx, od = sys.argv[1:5]
rows = {}
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l)
    rows[r['A/P #']] = (r['Res/Com'], bare_key(raw_key(r)))
contact = json.load(open(f"{w}/shared/contacts.json"))
apps = json.load(open(f"{w}/shared/applicants.json"))
links = collections.defaultdict(dict)          # basis -> ap -> pid
for f in ('links_x', 'links_c', 'links_a', 'links_e', 'links_b'):
    for l in open(f"{w}/{f}.jsonl"):
        y = json.loads(l); links[y['basis']][y['ap']] = y['pid']
RULES = [('opendata-xy', 'x:opendata-xy', None),
         ('c-nozip', 'c:no-zip-bare', None), ('a-nozip', 'a:cosa-pip-nozip', None), ('e-highway', 'e:highway', None),
         ('resid-a-zip', 'a:cosa-pip', 'RESID'), ('resid-c-otherzip', 'c:other-zip', 'RESID'),
         ('resid-b', 'b:edit1-street', 'RESID'),
         ('commer-c-otherzip', 'c:other-zip', 'COMMER'), ('commer-b', 'b:edit1-street', 'COMMER'),
         ('trade-a-zip', 'a:cosa-pip', 'TRADE'), ('trade-c-otherzip', 'c:other-zip', 'TRADE'),
         ('trade-b', 'b:edit1-street', 'TRADE')]
CIRC = {'opendata-xy', 'a-nozip', 'resid-a-zip', 'trade-a-zip'}
cand = collections.defaultdict(dict)           # ap -> rule -> pid
for name, basis, rc in RULES:
    for ap, pid in links[basis].items():
        if rc is None or rows[ap][0] == rc:
            cand[ap][name] = pid
conf = {ap for ap, d in cand.items() if len(set(d.values())) > 1}
assign = collections.defaultdict(list)         # rule -> [(ap, pid, rc, bare, applicant)]
for ap, d in cand.items():
    if ap not in conf:
        rule = next(n for n, _, _ in RULES if n in d)
        assign[rule].append((ap, d[rule], rows[ap][0], rows[ap][1], contact.get(ap, '')))
base = collections.defaultdict(list)
for l in open(f"{w}/base_links.jsonl"):
    y = json.loads(l); t = (y['ap'], y['pid'], y['rc'], y['bare'], y['applicant'])
    base[y['rc']].append(t); base[None].append(t)

pts = collections.defaultdict(set)
for l in open(f"{sa}/shared/cosa_pid.tsv"):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
owner, zipof, byzip, names = {}, {}, collections.defaultdict(list), collections.defaultdict(collections.Counter)
for l in open(f"{sa}/shared/owners.tsv"):
    pid, last, person, z = l.rstrip('\n').split('\t')
    owner[pid], zipof[pid] = last, z
    if z:
        byzip[z].append(pid)
        if person == '1' and last:
            names[z][last] += 1
have = set()
for f in ('links_base.jsonl', 'links_188new.jsonl'):
    for l in open(f"{sa}/shared/{f}"):
        have.add(json.loads(l)['pid'])
for f in glob.glob(f"{lx}/links-*.jsonl.gz"):
    for l in gzip.open(f):
        have.add(json.loads(l)['bcad_prop_id'])
have |= {t[1] for t in base[None]}
have0 = len(have)


def wilson(k, n):
    p, z = k / n, 1.96
    d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - m), 1), round(100 * (c + m), 1)]


def check(L):
    geo, own = [], []
    for ap, pid, rc, bare, a in L:
        t = bare.split(' ', 1)
        g = pts.get((t[0], t[1])) if len(t) == 2 else None
        if g:
            geo.append((pid, g))
        s, z = surname(a), zipof.get(pid)
        if rc == 'RESID' and apps.get(a, 0) <= 3 and s and z and 1 <= names[z][s] <= 3:
            own.append((pid, s, z))
    rnd = random.Random(188)
    res = {}
    smp = rnd.sample(geo, min(300, len(geo)))
    if smp:
        k = sum(pid in g for pid, g in smp)
        ctl = sum(bool(byzip.get(zipof.get(pid, ''))) and rnd.choice(byzip[zipof[pid]]) in g for pid, g in smp)
        res['geometry'] = {"judgeable": len(geo), "sampled": len(smp), "agree": k, "rate_pct": round(100 * k / len(smp), 1),
                           "ci95": wilson(k, len(smp)), "control_pct": round(100 * ctl / len(smp), 1)}
    smp = rnd.sample(own, min(300, len(own)))
    if smp:
        k = sum(owner.get(pid) == s for pid, s, z in smp)
        ctl = sum(owner.get(rnd.choice(byzip[z])) == s for pid, s, z in smp)
        res['owner'] = {"eligible": len(own), "sampled": len(smp), "agree": k, "rate_pct": round(100 * k / len(smp), 1),
                        "ci95": wilson(k, len(smp)), "control_pct": round(100 * ctl / len(smp), 1)}
    return res


def overlap(a, b):
    return a[1] >= b[0] and a[0] <= b[1]


B = {rc: check(L) for rc, L in base.items()}
out = {"conflicts_excluded": len(conf), "group_properties_before": have0,
       "baseline_proxy": {str(rc): dict(links=len(base[rc]), **v) for rc, v in B.items()}, "rules": {}}
os.makedirs(od, exist_ok=True)
for name, _, rc in RULES:
    L = sorted(assign.get(name, []), key=lambda t: (len(t[0]), t[0]))
    res = check(L)
    b = B[rc] if rc else dict(B[None], owner=B['RESID']['owner'])
    g_ok = 'geometry' in res and res['geometry']['sampled'] >= 30 and overlap(res['geometry']['ci95'], b['geometry']['ci95'])
    o = res.get('owner')
    o_judged = bool(o and o['sampled'] >= 30 and 'owner' in b)
    o_ok = overlap(o['ci95'], b['owner']['ci95']) if o_judged else None
    passes = g_ok and o_ok is not False and (name not in CIRC or o_ok is True)
    both = [(cand[ap][name], cand[ap]['opendata-xy']) for ap in cand if name in cand[ap] and 'opendata-xy' in cand[ap]]
    xy = {"both_fire": len(both), "same_property_pct": round(100 * sum(a == b for a, b in both) / len(both), 1)} \
        if both and name != 'opendata-xy' else None
    props = {t[1] for t in L}
    res = {"vs_opendata_xy": xy, "links": len(L), "properties": len(props), "first_permit_properties": len(props - have),
           **res, "geometry_circular": name in CIRC, "geometry_ok": g_ok, "owner_ok": o_ok, "passes": passes}
    if passes and not name.startswith('trade'):
        have |= props
        with gzip.GzipFile(f"{od}/links-{name}.jsonl.gz", 'wb', mtime=0) as fh:
            for ap, pid, *_ in L:
                fh.write((json.dumps({"ap_number": ap, "bcad_prop_id": pid, "rule": name}) + "\n").encode())
    out["rules"][name] = res
out["first_permit_properties_exported"] = len(have) - have0
print(json.dumps(out, indent=1))
