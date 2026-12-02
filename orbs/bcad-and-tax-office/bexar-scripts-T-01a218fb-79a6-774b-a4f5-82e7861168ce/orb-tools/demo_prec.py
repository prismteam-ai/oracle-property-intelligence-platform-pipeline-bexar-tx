"""SA demolition layer (DemolitionLocations/1) precision. PropID came from a point-to-parcel join, so two
independent checks, each a 300 sample (seed 188) with a random same-zip control:
  geometry: a COSA address point for STNO + bare STNAME lies in the PropID parcel (cosa_pid.tsv)
  situs:    STNO + bare STNAME equals the bare situs key of PropID in the current BCAD situs
Reported for all rows with a PropID and for the first-permit subset (PropID not in #199's group).
Usage: demo_prec.py <rows.jsonl> <situs.tsv> <cosa_pid.tsv> <owners.tsv> <permit_pids_199.txt>"""
import collections, json, math, os, random, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key  # noqa: E402

rowsf, situs, cosap, ownf, havef = sys.argv[1:6]
have = set(open(havef).read().split())
sk = collections.defaultdict(set)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    sk[pid].add(bare_key(k))
pts = collections.defaultdict(set)
for l in open(cosap):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
zipof, byzip = {}, collections.defaultdict(list)
for l in open(ownf):
    pid, _, _, z = l.rstrip('\n').split('\t')
    zipof[pid] = z; byzip[z].append(pid)
L = []
for l in open(rowsf):
    a = json.loads(l)['attributes']
    pid = str(a.get('PropID') or '').strip()
    if pid and pid not in ('0', '-1'):
        L.append((pid, bare_key(f"{a.get('STNO') or ''} {a.get('STNAME') or ''}".strip())))


def wilson(k, n):
    p, z = k / n, 1.96
    d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - m), 1), round(100 * (c + m), 1)]


def run(S):
    res, rnd = {"rows": len(S), "properties": len({p for p, _ in S}),
                "in_current_situs": len({p for p, _ in S if p in sk})}, random.Random(188)
    geo = [(p, pts[tuple(k.split(' ', 1))]) for p, k in S if len(k.split(' ', 1)) == 2 and pts.get(tuple(k.split(' ', 1)))]
    sit = [(p, k) for p, k in S if p in sk and k[:1].isdigit()]
    for name, J, ok in (('geometry', geo, lambda p, g: p in g), ('situs', sit, lambda p, k: k in sk.get(p, ()))):
        smp = rnd.sample(J, min(300, len(J)))
        if not smp:
            continue
        k = sum(ok(p, v) for p, v in smp)
        ctl = sum(bool(zipof.get(p)) and ok(rnd.choice(byzip[zipof[p]]), v) for p, v in smp)
        res[name] = {"judgeable": len(J), "sampled": len(smp), "rate_pct": round(100 * k / len(smp), 1),
                     "ci95": wilson(k, len(smp)), "control_pct": round(100 * ctl / len(smp), 1)}
    return res


print(json.dumps({"all": run(L), "first_permit": run([t for t in L if t[0] not in have])}, indent=1))
