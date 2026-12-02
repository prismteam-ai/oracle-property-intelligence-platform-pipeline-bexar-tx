"""Rule (e): highway names. Canonicalize the street name on both sides (permit and BCAD situs) to a road id,
dropping directionals and frontage/access words:
  IH / I / I-10 / INTERSTATE n -> IH n     LOOP / LP n -> LP n         FM n -> FM n
  US / US HWY / US HIGHWAY n   -> US n     SH / STATE HWY|HIGHWAY n -> SH n
  HWY / HIGHWAY n -> US n for 281, 87, 181, 90, else SH n
  bare 410 / 1604 -> LP; bare 10 / 35 / 37 -> IH; bare 281 -> US; MILITARY DR / HWY -> MILITARY
Link a #188-unmatched permit (not linked by rule c no-zip) when (house number, road id, zip) is held by
exactly one BCAD property. Names that do not canonicalize to a road id are not part of the rule.
Usage: rule_e.py <shared-dir> <situs.tsv> <exclude_links.jsonl> <out.jsonl>"""
import collections, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import raw_key, road, split  # noqa: E402

sh, situs, excl, out = sys.argv[1:5]
idx = collections.defaultdict(set)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    n, name = split(k)
    rd = road(name) if n else None
    if rd:
        idx[(n.lstrip('0'), rd, z)].add(pid)
skip = {json.loads(l)['ap'] for l in open(excl) if json.loads(l)['basis'] == 'c:no-zip-bare'}
c = collections.Counter()
with open(out, "w") as fh:
    for l in open(f"{sh}/unl.jsonl"):
        r = json.loads(l)
        if r['reason'] != 'unmatched' or r['A/P #'] in skip:
            continue
        n, name = split(raw_key(r))
        rd = road(name) if n else None
        if not rd:
            continue
        c['highway_rows'] += 1
        h = idx.get((n.lstrip('0'), rd, r['Zip'].strip()), set())
        if len(h) == 1:
            c['e:highway'] += 1
            fh.write(json.dumps({"ap": r['A/P #'], "pid": next(iter(h)), "basis": "e:highway",
                                 "applicant": r.get("applicant", ""), "detail": [n.lstrip("0"), rd]}) + "\n")
        else:
            c['multi' if h else 'no_match'] += 1
print(json.dumps(c))
