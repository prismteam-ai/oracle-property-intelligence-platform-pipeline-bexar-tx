"""Street aliases learned from SA legacy Hansen Parcel keys, plus token/number-range matching, with validation.
The Parcel key appears only on rows without Str# (address in Loc), so aliases come from those rows: within one
Parcel key, rows whose Loc address links (links_l loc_pid) must all point to ONE BCAD ID P; another row in the
same key whose Loc street (bare) is absent from P's zip, with a house number inside the linked rows' number range
(+-50), yields alias (zip, old street) -> P's current bare street. An alias is kept only if every observation agrees.
Apply (rows unmatched after every earlier rule and export, 1998-2021, from rule_u's scope):
  alias:  (zip, bare street) has an alias -> number + new street unique in that zip (bare key)
  token:  same zip, exactly one situs street whose token set equals the permit street's token set (order-free,
          highway words canonicalized by road()), house number inside that street's situs number range, and the
          exact number + street held by one property; that bare street must be ONE full street in the zip
          (e.g. RIVER GLN W and RIVER VIS W both strip to RIVER W, so neither is used)
Validation: (1) holdout of 10% of Parcel groups (seed 188): aliases learned on the other 90%, applied to the held-out
groups' unlinked rows, must land on the group's P; (2) 10% of #188-matched permits (seed 188) rerun through
alias+token must keep their parcel. Cause breakdown for 200 random still-unmatched rows.
Usage: alias.py <sa-work> <export-dir> <situs.tsv> <first-permit-group pids.txt> <out-dir>"""
import collections, glob, gzip, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import Situs, bare_key, road  # noqa: E402

w, x, situs, havef, od = sys.argv[1:6]
UNIT = re.compile(r"\b(?:BLDG|BUILDING|SUITE|STE|APT|UNIT|LOT|SPC|SPACE)\s*[:#]?\s*[A-Z0-9-]*|#\s*[A-Z0-9-]+")
ADDR = re.compile(r"\b(\d{1,6})\s+((?:[NSEW]{1,2}\s+)?[A-Z][A-Z0-9 .'/-]*?)\s*(?=\(|,|:|;|\bFOR\b|\bAND\b|&|$)")


def loc_addr(loc):
    m = ADDR.search(' '.join(UNIT.sub(' ', loc.upper().replace('\n', ' ')).split()))
    return (m[1], bare_key(m[2].strip())) if m else None


have = set(open(havef).read().split())
S = Situs(situs)
streets = collections.defaultdict(lambda: collections.defaultdict(set))   # zip -> bare street -> {numbers}
prop = collections.defaultdict(set)                                       # (zip, bare key) -> pids
pid_street = collections.defaultdict(set)
for (k, z), pids in S.bare.items():
    t = k.split(' ', 1)
    if len(t) == 2 and t[0].isdigit():
        streets[z][t[1]].add(int(t[0])); prop[(z, k)] |= pids
        for p in pids:
            pid_street[p].add((t[0], t[1]))
nstreet = collections.defaultdict(set)                                    # (zip, bare street) -> norm streets
for (k, z) in S.norm:
    b = bare_key(k).split(' ', 1); n = k.split(' ', 1)
    if len(b) == 2 and len(n) == 2 and b[0].isdigit():
        nstreet[(z, b[1])].add(n[1])
bare_cty = collections.defaultdict(set)
for (k, z), p in S.bare.items():
    bare_cty[k] |= p
street_cty = collections.defaultdict(set)
for z, d in streets.items():
    for s in d:
        street_cty[s].add(z)

# ---- learn
loc_pid = {}
for l in open(f"{w}/links_l.jsonl"):
    y = json.loads(l)
    if y['detail'].get('loc_pid'):
        loc_pid[y['ap']] = y['detail']['loc_pid']
groups = collections.defaultdict(list)
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l)
    p = (r.get('Parcel') or '').strip()
    if p:
        groups[p].append((r['A/P #'], loc_addr(r['Loc'])))


def learn(keys):
    obs = collections.defaultdict(set)
    for g in keys:
        rows = groups[g]
        P = {loc_pid[a] for a, _ in rows if a in loc_pid}
        if len(P) != 1:
            continue
        P = P.pop(); z = S.pid_zip.get(P, '')
        nums = [int(la[0]) for a, la in rows if a in loc_pid and la]
        new = {s for _, s in pid_street[P]}
        if not nums or len(new) != 1 or not z:
            continue
        lo, hi = min(nums) - 50, max(nums) + 50
        for a, la in rows:
            if a in loc_pid or not la or la[1] in streets[z] or not (lo <= int(la[0]) <= hi):
                continue
            obs[(z, la[1])].add(next(iter(new)))
    return {k: v.pop() for k, v in obs.items() if len(v) == 1}


def tok(s):
    return frozenset((road(s) or s).split())


tokidx = collections.defaultdict(lambda: collections.defaultdict(set))   # zip -> tokenset -> streets
for z, d in streets.items():
    for s in d:
        tokidx[z][tok(s)].add(s)


def match(num, street, z, A):
    if not (num.isdigit() and z):
        return None, None
    if (z, street) in A:
        p = prop.get((z, f"{num} {A[(z, street)]}"), set())
        return (next(iter(p)), 'alias') if len(p) == 1 else (None, None)
    cands = tokidx[z].get(tok(street), set()) - {street}
    if len(cands) == 1 and len(nstreet[(z, next(iter(cands)))]) == 1:
        s = next(iter(cands)); ns = streets[z][s]
        if min(ns) <= int(num) <= max(ns):
            p = prop.get((z, f"{num} {s}"), set())
            if len(p) == 1:
                return next(iter(p)), 'token'
    return None, None


res = {}
rnd = random.Random(188)
keys = sorted(groups); hold = set(rnd.sample(keys, len(keys) // 10))
A90 = learn([g for g in keys if g not in hold])
ok = tot = 0
for g in hold:
    rows = groups[g]
    P = {loc_pid[a] for a, _ in rows if a in loc_pid}
    if len(P) != 1:
        continue
    P = P.pop(); z = S.pid_zip.get(P, '')
    for a, la in rows:
        if a in loc_pid or not la:
            continue
        p, how = match(la[0], la[1], z, A90)
        if p:
            tot += 1; ok += p == P
res['holdout_groups'] = {"aliases_learned_90pct": len(A90), "linked": tot, "same_parcel": ok,
                         "pct": round(100 * ok / tot, 1) if tot else None}
A = learn(keys)
res['aliases'] = len(A)
with open(f"{od}/aliases.jsonl", 'w') as fh:
    for (z, s), n in sorted(A.items()):
        fh.write(json.dumps({"zip": z, "old": s, "new": n}) + "\n")

# ---- matched-permit holdout (no regression): permit's own street is replaced by nothing; rerun match on its key
base = [(y['ap'], y['pid']) for y in map(json.loads, open(f"{w}/shared/links_base.jsonl"))]
smp = [{"ap": a, "pid": p} for a, p in rnd.sample(base, len(base) // 10)]
del base
need = {y['ap'] for y in smp}
rows_all = {}
for l in open(f"{w}/rows_full.jsonl"):
    r = json.loads(l)
    if r['A/P #'] in need:
        rows_all[r['A/P #']] = {f: r.get(f, '') for f in ('Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir', 'Zip')}
same = changed = nolink = 0
for y in smp:
    r = rows_all.get(y['ap'])
    if not r:
        continue
    k = bare_key(' '.join(r.get(f, '').strip() for f in ('Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir') if r.get(f, '').strip()))
    t = k.split(' ', 1)
    if len(t) != 2:
        continue
    p = prop.get((r['Zip'].strip(), k), set())
    if len(p) == 1:
        p, how = next(iter(p)), 'direct'
    else:
        p, how = match(t[0], t[1], r['Zip'].strip(), A)
    if not p:
        nolink += 1
    elif p == y['pid']:
        same += 1
    else:
        changed += 1
res['matched_holdout'] = {"sampled": same + changed + nolink, "same": same, "different": changed, "unlinked": nolink,
                          "pct_same_of_linked": round(100 * same / (same + changed), 2) if same + changed else None}

# ---- apply to the unmatched scope
done = set()
for f in glob.glob(f"{w}/links_*.jsonl") + glob.glob(f"{w}/shared/links_*.jsonl"):
    for l in open(f):
        done.add(json.loads(l)['ap'])
for f in glob.glob(f"{x}/links-*.jsonl.gz"):
    for l in gzip.open(f):
        done.add(json.loads(l)['ap_number'])
c, links, unm = collections.Counter(), [], []
for l in open(f"{w}/shared/unl.jsonl"):
    r = json.loads(l)
    if r['reason'] != 'unmatched' or r['A/P #'] in done or not ('1998' <= r['Iss. Date'][-4:] <= '2021'):
        continue
    c['scope'] += 1
    k = bare_key(' '.join(r.get(f, '').strip() for f in ('Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir') if r.get(f, '').strip()))
    t = k.split(' ', 1); z = r['Zip'].strip()
    p, how = match(t[0], t[1], z, A) if len(t) == 2 else (None, None)
    if p:
        c[how] += 1
        links.append({"ap": r['A/P #'], "pid": p, "basis": how, "key": k, "zip": z, "loc": r['Loc'].strip()[:40],
                      "first_permit": p not in have})
    else:
        unm.append((r, k, t, z))
res['apply'] = dict(c)
fp = {y['pid'] for y in links if y['first_permit']}
res['apply_first_permit_properties'] = len(fp)
res['apply_first_permit_by_basis'] = {b: len({y['pid'] for y in links if y['first_permit'] and y['basis'] == b}) for b in ('alias', 'token')}
with open(f"{od}/links.jsonl", 'w') as fh:
    for y in links:
        fh.write(json.dumps(y) + "\n")


# ---- cause breakdown, 200 random still-unmatched
def cause(r, k, t, z):
    if UNIT.search(r['Str Name'].upper()) or re.search(r'\b(APT|STE|SUITE|UNIT|BLDG|#)\b', (r['Loc'] or '').upper()):
        u = True
    else:
        u = False
    if len(t) != 2:
        return 'no_parsable_street'
    if road(t[1]):
        return 'highway'
    if not z:
        return 'no_zip'
    if t[1] in streets[z]:
        ns = streets[z][t[1]]
        if len(prop.get((z, k), ())) > 1:
            return 'ambiguous'
        n = int(t[0]) if t[0].isdigit() else -1
        return 'number_in_range_absent' + ('+unit' if u else '') if min(ns) <= n <= max(ns) else 'number_out_of_range'
    return ('street_missing_in_zip_exists_countywide' if street_cty.get(t[1]) else 'street_missing_countywide') + ('+unit' if u else '')


s200 = rnd.sample(unm, min(200, len(unm)))
res['cause_200'] = dict(collections.Counter(cause(*u) for u in s200).most_common())
res['cause_all'] = dict(collections.Counter(cause(*u) for u in unm).most_common())
json.dump(res, open(f"{od}/result.json", 'w'), indent=1)
print(json.dumps(res, indent=1))
