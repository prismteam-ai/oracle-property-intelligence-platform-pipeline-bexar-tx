"""Reconcile our BCAD Real/MH 2026 accounts against the 2026 certified totals (7/18/2026).
Inputs: scan TSVs (pid, type, cats, udi, totally_exempt, appeals, exemptions, udi_pids, owner, created, mv26).
Prints our counts by state category (a property counts once per category it has, like the totals report),
accounts created after certification, zero-value 2026 rolls, UDI groups, and appeal-pending accounts.
Usage: reconcile.py <scan.tsv> [...]"""
import collections, json, sys

CERT = {"A": 603239, "B": 9376, "C1": 37969, "D1": 6222, "D2": 1572, "E": 17977, "ERROR": 92, "F1": 24294,
        "F2": 559, "M1": 17473, "O": 24626, "X": 14138, "G1": 1137, "G3": 43, "J": 497, "L1": 41023, "L2": 1658, "S": 990}
rows = {}
for f in sys.argv[1:]:
    for l in open(f):
        p = l.rstrip('\n').split('\t')
        p += [''] * (11 - len(p))
        rows[p[0]] = p
cat = collections.Counter(); types = collections.Counter()
post = collections.Counter(); zero = 0; nocat = 0; udi = 0; udi_ref = set(); arb = 0; err = 0
for pid, p in rows.items():
    if p[1] == 'ERR':
        err += 1; continue
    types[p[1]] += 1
    cs = {('J' if c.startswith('J') else c) for c in p[2].split(',') if c}
    if p[4] == '1':
        cs.add('X')
    if not cs:
        nocat += 1
    for c in cs:
        cat[c] += 1
    if p[9] and p[9] > '2026-07-18':
        post[p[9][:7]] += 1
    if p[10] in ('0', ''):
        zero += 1
    if p[3] != '0':
        udi += 1; udi_ref |= set(p[7].split(','))
    if p[5] != '0':
        arb += 1
out = {"accounts": len(rows), "read_errors": err, "types": types, "no_state_category": nocat,
       "created_after_2026-07-18": dict(sorted(post.items())), "created_after_total": sum(post.values()),
       "zero_or_missing_2026_market_value": zero, "udi_accounts": udi,
       "udi_referenced_ids_not_ours": len(udi_ref - set(rows) - {''}), "with_appeal_records": arb,
       "by_category": {k: {"ours": cat.get(k, 0), "certified": v, "diff": v - cat.get(k, 0)} for k, v in CERT.items()},
       "ours_other_categories": {k: v for k, v in cat.items() if k not in CERT}}
json.dump(sorted(udi_ref - set(rows) - {''}), open('/home/user/workspace/bcad-missing2/udi-not-ours.json', 'w'))
print(json.dumps(out, indent=1))
