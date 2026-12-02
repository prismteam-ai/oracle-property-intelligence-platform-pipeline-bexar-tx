"""Per-month OCR quality proxy: share of extracted rows whose permit looks like NNNNNL, whose
valuation reads >= 100,000, and whose house number and street are present.
usage: python3 quality.py  -> prints month, rows, proxy
"""
import collections, glob, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
m = collections.defaultdict(lambda: [0, 0])
for p in glob.glob(os.path.join(HERE, 'raw_*.jsonl')):
    for l in open(p):
        r = json.loads(l)
        v = int(re.sub(r'\D', '', r['valuation']) or 0)
        ok = (re.fullmatch(r'\d{5}[A-Z]', r['permit'].upper()) and v >= 100000 and r['house'] and r['street'])
        m[r['cov']][0] += 1
        m[r['cov']][1] += bool(ok)
for cov in sorted(m):
    n, ok = m[cov]
    print(cov, n, round(ok / n, 2))
