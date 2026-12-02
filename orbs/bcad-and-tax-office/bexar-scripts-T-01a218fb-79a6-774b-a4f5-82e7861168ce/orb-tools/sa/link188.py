"""Apply the #188 rules to every in-scope row; write results.jsonl (ap, basis/reason, candidates)
and print the counts to compare with the #188 PR body.
Usage: link188.py <rows.jsonl> <situs.tsv> <out-results.jsonl>"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import Situs, link188  # noqa: E402

rows, situs, out = sys.argv[1:4]
S = Situs(situs)
c = collections.Counter()
with open(out, "w") as fh:
    for l in open(rows):
        r = json.loads(l)
        basis, reason, cands = link188(r, S)
        key = basis or reason
        if reason == 'unmatched':
            key += ':zip' if r['Zip'].strip() else ':no-zip'
        c[key] += 1
        fh.write(json.dumps({"ap": r["A/P #"], "basis": basis, "reason": reason, "cands": cands[:20]}) + "\n")
print(json.dumps(dict(sorted(c.items())), indent=1))
want = {"street+zip": 781844, "street-unique-no-zip": 109241, "normalized:street+zip": 293255,
        "normalized:street-unique-no-zip": 33053, "bare-street+zip": 162460, "unmatched:zip": 277766,
        "unmatched:no-zip": 91141, "no-street-number": 79154, "ambiguous:raw": 34702, "ambiguous:normalized": 1578,
        "ambiguous:bare": 7513}
print("diff vs #188:", {k: c[k] - v for k, v in want.items() if c[k] != v})
