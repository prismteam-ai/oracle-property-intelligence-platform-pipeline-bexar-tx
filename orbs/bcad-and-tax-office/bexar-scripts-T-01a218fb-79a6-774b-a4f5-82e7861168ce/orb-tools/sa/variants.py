"""Try normalizer variants against the #188 counts (only rows the raw rules leave unlinked)."""
import collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import addr  # noqa: E402

todo = []
for a, b in zip(open(sys.argv[1]), open(sys.argv[2])):
    x = json.loads(b)
    if x['basis'] not in ('street+zip', 'street-unique-no-zip') and x['reason'] not in ('ambiguous:raw', 'no-street-number'):
        r = json.loads(a)
        todo.append({k: r[k] for k in ('Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir', 'Zip')})
situs = [tuple(l.rstrip('\n').split('\t')[:3]) + (None,) for l in open(sys.argv[3])]
want = {"normalized:street+zip": 293255, "normalized:street-unique-no-zip": 33053, "bare-street+zip": 162460,
        "unmatched:zip": 277766, "unmatched:no-zip": 91141, "ambiguous:normalized": 1578, "ambiguous:bare": 7513}
orig_nt = addr.norm_tokens


def v_alltok(key):  # C1 + C2 on every token after the number
    t = key.upper().replace('.', ' ').replace(',', ' ').split()
    i = 1 if t and t[0][:1].isdigit() else 0
    return t[:i] + [addr.C2.get(x, addr.C1.get(x, x)) for x in t[i:]]


def v_c2all(key):
    t = orig_nt(key)
    i = 1 if t and t[0][:1].isdigit() else 0
    return t[:i] + [addr.C2.get(x, x) for x in t[i:]]


def v_nodot(key):
    t = key.upper().replace(',', ' ').split()
    t = [x.replace('.', '') for x in t]
    return orig_nt(' '.join(t))


def v_suffix_any_pos(key):  # C1 on the last token, and on any token followed only by directionals
    t = key.upper().replace('.', ' ').replace(',', ' ').split()
    i = 1 if t and t[0][:1].isdigit() else 0
    t = t[:i] + [addr.C2.get(x, x) if (k == i or k == len(t) - 1) else x for k, x in enumerate(t[i:], start=i)]
    if len(t) > i + 1 and t[-1] in addr.C1:
        t[-1] = addr.C1[t[-1]]
    elif len(t) > i + 2 and t[-1] in addr.DIRS and t[-2] in addr.C1:
        t[-2] = addr.C1[t[-2]]
    return t


def v_sfx_nodot(key):
    return v_suffix_any_pos(' '.join(x.replace('.', '') for x in key.upper().replace(',', ' ').split()))


def v_sfx_nodot_c1short(key):  # C1 also when the street is only the suffix word after the number
    t = ' '.join(x.replace('.', '') for x in key.upper().replace(',', ' ').split()).split()
    i = 1 if t and t[0][:1].isdigit() else 0
    t = t[:i] + [addr.C2.get(x, x) if (k == i or k == len(t) - 1) and len(t) > i + 1 else x for k, x in enumerate(t[i:], start=i)]
    if len(t) > i + 1 and t[-1] in addr.C1:
        t[-1] = addr.C1[t[-1]]
    elif len(t) > i + 2 and t[-1] in addr.DIRS and t[-2] in addr.C1:
        t[-2] = addr.C1[t[-2]]
    return t


for name, fn in [("sfx_nodot", v_sfx_nodot), ("sfx_nodot_guard", v_sfx_nodot_c1short)]:
    addr.norm_tokens = fn
    S = addr.Situs.__new__(addr.Situs)
    S.raw, S.raw_nozip = {}, {}
    S.norm, S.norm_nozip, S.bare = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    for k, z, pid, _ in situs:
        n = addr.norm_key(k)
        S.norm[(n, z)].add(pid); S.norm_nozip[n].add(pid); S.bare[(addr.bare_key(k), z)].add(pid)
    c = collections.Counter()
    for r in todo:
        b, reason, _ = addr.link188(r, S)
        key = b or reason
        if reason == 'unmatched':
            key += ':zip' if r['Zip'].strip() else ':no-zip'
        c[key] += 1
    print(name, {k: c[k] - v for k, v in want.items()}, flush=True)
addr.norm_tokens = orig_nt
