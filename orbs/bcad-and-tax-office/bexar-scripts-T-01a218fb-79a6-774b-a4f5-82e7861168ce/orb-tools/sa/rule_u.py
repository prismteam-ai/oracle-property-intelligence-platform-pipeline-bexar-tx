"""Rule (u): SA legacy rows unmatched after #188, 1998-2021, never linked by any earlier rule (sa-work
links_*.jsonl, any basis) nor exported. Strip a unit from the street name (APT/STE/SUITE/UNIT/BLDG/LOT/SPC/
SPACE/# + id, or a trailing short token with a digit, e.g. "FREDERICKSBURG 117"), but never from a numbered road
(IH/LOOP/FM/US/SH/HWY/CR/COUNTY ROAD n). Only rows whose key changed are new; the unchanged ones were already
tried by #188 and rule c. Cascade on the cleaned key, unique property only (ambiguous stays unlinked):
  u:zip-norm, u:zip-bare (same zip), then u:nozip-norm, u:nozip-bare (unique in the county, zip ignored).
Usage: rule_u.py <sa-work> <export-dir> <situs.tsv> <out.jsonl> [sample_n]"""
import collections, glob, gzip, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import Situs, bare_key, norm_key, road  # noqa: E402

w, x, situs, out = sys.argv[1:5]
n_sample = int(sys.argv[5]) if len(sys.argv) > 5 else 0
UNIT = re.compile(r"\s*(?:\b(?:APT|APARTMENT|STE|SUITE|UNIT|BLDG|BUILDING|LOT|SPC|SPACE|RM|ROOM)\b\.?\s*[:#]?\s*[A-Z0-9-]*|#\s*[A-Z0-9-]*)\s*$")
TRAIL = re.compile(r"^(.*[A-Z].*?)\s+([A-Z]?\d{1,5}[A-Z]?|\d+-[A-Z0-9]+)$")
ROADW = re.compile(r"\b(IH|I|LOOP|LP|FM|US|SH|HWY|HIGHWAY|CR|COUNTY ROAD|RR|RM|SPUR|ROUTE|RTE|STATE)$")

done = set()
for f in glob.glob(f"{w}/links_*.jsonl") + glob.glob(f"{w}/shared/links_*.jsonl"):
    for l in open(f):
        done.add(json.loads(l)['ap'])
for f in glob.glob(f"{x}/links-*.jsonl.gz"):
    for l in gzip.open(f):
        done.add(json.loads(l)['ap_number'])


def clean(name):
    s = name.upper().strip()
    for _ in range(2):
        s2 = UNIT.sub('', s).strip()
        if s2 != s and s2:
            s = s2; continue
        m = TRAIL.match(s)
        if m and not ROADW.search(m.group(1)) and not road(s):
            s = m.group(1).strip(); continue
        break
    return s


S = Situs(situs)
bare_cty = collections.defaultdict(set)
for (k, z), p in S.bare.items():
    bare_cty[k] |= p
rows = []
c = collections.Counter()
for l in open(f"{w}/shared/unl.jsonl"):
    r = json.loads(l)
    if r['reason'] != 'unmatched' or r['A/P #'] in done or not ('1998' <= r['Iss. Date'][-4:] <= '2021'):
        continue
    c['candidates'] += 1
    name = ' '.join(r.get(k, '').strip() for k in ('PreDir', 'Str Name', 'Suffix', 'PostDir') if r.get(k, '').strip())
    cn = clean(name)
    if (cn == name.upper().strip() and not os.environ.get("U_ALL")) or not r["Str#"].strip():
        continue
    rows.append((r, f"{r['Str#'].strip()} {cn}", name))
c['key_changed'] = len(rows)
if n_sample:
    rows = random.Random(188).sample(rows, min(n_sample, len(rows)))
with open(out, 'w') as fh:
    for r, k, orig in rows:
        z = r['Zip'].strip()
        n, b = norm_key(k), bare_key(k)
        for basis, cand in (('u:zip-norm', S.norm.get((n, z)) if z else None), ('u:zip-bare', S.bare.get((b, z)) if z else None),
                            ('u:nozip-norm', S.norm_nozip.get(n)), ('u:nozip-bare', bare_cty.get(b))):
            if not cand:
                continue
            if len(cand) == 1:
                c[basis] += 1
                fh.write(json.dumps({"ap": r['A/P #'], "pid": next(iter(cand)), "basis": basis, "applicant": r.get('applicant', ''),
                                     "detail": {"from": f"{r['Str#'].strip()} {orig}", "key": k, "zip": z, "rc": r['Res/Com'].strip()}}) + "\n")
            else:
                c['ambiguous'] += 1
            break
        else:
            c['none'] += 1
print(json.dumps(dict(c)))
