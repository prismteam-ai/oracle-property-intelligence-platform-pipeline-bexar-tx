"""Idea 1, address ranges: a property's range on a street is min..max of the house numbers it holds there,
from BCAD situs and from COSA address points inside its parcel (shared/cosa_pid.tsv). A still-unmatched
numbered permit whose number is on neither source for that street links when the number, with the same
parity as the range ends, falls inside exactly one property's range on that bare street name, and that
property is in the permit's zip (zip from situs or the parcel layer; no-zip permits need county-unique).
Usage: rule_r.py <remaining_rows.jsonl> <situs.tsv> <cosa_pid.tsv> <out.jsonl>"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, raw_key  # noqa: E402

rem, situs, cp, out = sys.argv[1:5]
nums = collections.defaultdict(lambda: collections.defaultdict(set))   # name -> pid -> numbers
zips = collections.defaultdict(set)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    t = bare_key(k).split(' ', 1)
    if len(t) == 2 and t[0].isdigit():
        nums[t[1]][pid].add(int(t[0])); zips[pid].add(z)
for l in open(cp):
    name, n, pid, z = l.rstrip('\n').split('\t')
    nums[name][pid].add(int(n)); zips[pid].add(z)
spans = collections.defaultdict(list)                                    # name -> [(lo, hi, pid)]
known = collections.defaultdict(set)                                     # name -> all numbers
for name, d in nums.items():
    for pid, s in d.items():
        known[name] |= s
        if len(s) >= 2:
            spans[name].append((min(s), max(s), pid))
c = collections.Counter()
with open(out, 'w') as fh:
    for l in open(rem):
        r = json.loads(l)
        if r['_g'] != 'numbered':
            continue
        t = bare_key(raw_key(r)).split(' ', 1)
        if len(t) != 2 or not t[0].isdigit():
            continue
        n, name, z = int(t[0]), t[1], r['Zip'].strip()
        if n in known.get(name, ()):
            c['number_known_on_street'] += 1; continue
        if name not in nums:
            c['street_unknown'] += 1; continue
        c['candidate_rows'] += 1
        h = {pid for lo, hi, pid in spans.get(name, ()) if lo <= n <= hi and lo % 2 == n % 2 == hi % 2}
        if z:
            h = {p for p in h if z in zips[p]}
        if len(h) == 1:
            b = 'r:range' if z else 'r:range-nozip'
            c[b] += 1
            fh.write(json.dumps({"ap": r['A/P #'], "pid": h.pop(), "basis": b,
                                 "applicant": r.get('Primary Applicant', ''), "detail": [n, name]}) + "\n")
        else:
            c['multi' if h else 'no_span'] += 1
print(json.dumps(c))
