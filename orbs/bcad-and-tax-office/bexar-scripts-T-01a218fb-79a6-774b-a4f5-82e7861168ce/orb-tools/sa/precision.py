"""Owner-name precision check, the #188 method: links whose applicant looks like a homeowner (applicant
string on at most 3 permits, no contractor words), and whose applicant surname belongs to 1-3 person
owners in the linked property's zip, are eligible; a link agrees when the linked property's owner
surname equals the applicant surname. 300 random eligible links per basis, plus a control that replaces
each sampled link's property with a random property in the same zip.
Usage: precision.py <shared-dir> <seed> <links.jsonl> [more links files...]  -> JSON on stdout"""
import collections, json, math, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import surname  # noqa: E402

sh, seed, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
apps = json.load(open(f"{sh}/applicants.json"))
owner, zipof, byzip, names_in_zip = {}, {}, collections.defaultdict(list), collections.defaultdict(collections.Counter)
for l in open(f"{sh}/owners.tsv"):
    pid, last, person, z = l.rstrip('\n').split('\t')
    owner[pid], zipof[pid] = last, z
    if z:
        byzip[z].append(pid)
        if person == '1' and last:
            names_in_zip[z][last] += 1


def wilson(k, n):
    if not n:
        return None
    p, zc = k / n, 1.96
    d = 1 + zc * zc / n
    c = (p + zc * zc / (2 * n)) / d
    h = zc * math.sqrt(p * (1 - p) / n + zc * zc / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


elig, total = collections.defaultdict(list), collections.Counter()
for f in files:
    for l in open(f):
        x = json.loads(l)
        total[x['basis']] += 1
        a = x['applicant']
        if apps.get(a, 0) > 3:
            continue
        s = surname(a)
        z = zipof.get(x['pid'])
        if not s or not z or not (1 <= names_in_zip[z][s] <= 3):
            continue
        elig[x['basis']].append((x['pid'], s, z))
rng = random.Random(seed)
out = {}
for b in sorted(total):
    e = elig[b]
    smp = rng.sample(e, min(300, len(e)))
    agree = sum(1 for pid, s, z in smp if owner.get(pid) == s)
    ctrl = sum(1 for pid, s, z in smp if owner.get(rng.choice(byzip[z])) == s)
    out[b] = {"links": total[b], "eligible": len(e), "sampled": len(smp), "agree": agree,
              "rate_pct": round(100 * agree / len(smp), 1) if smp else None, "ci95": wilson(agree, len(smp)),
              "control_agree": ctrl, "control_pct": round(100 * ctrl / len(smp), 1) if smp else None}
print(json.dumps(out, indent=1))
