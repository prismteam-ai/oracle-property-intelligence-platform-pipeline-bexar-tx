"""Candidate rules for #188-unmatched SA legacy rows; each needs exactly one property.
Usage: rules.py <b|c> <shared-dir> <situs.tsv> <out-links.jsonl>
  b  edit-distance-1 street name (suffix-less, >= 4 letters) in the same zip and house number
  c  zip inferred: c:no-zip-bare   row without zip, suffix-less key unique in the county
                   c:other-zip     row with a zip where the key is absent, key unique in the county
                                   (normalized key first, then suffix-less key)
Writes links {ap, pid, basis, applicant, detail}; prints counts."""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, edit1, norm_key, raw_key  # noqa: E402

mode, sh, situs, out = sys.argv[1:5]
c = collections.Counter()
if mode == "b":
    idx = collections.defaultdict(lambda: collections.defaultdict(set))  # (zip, number) -> street -> pids
    for l in open(situs):
        k, z, pid, _ = l.rstrip('\n').split('\t')
        t = bare_key(k).split(' ', 1)
        if len(t) == 2 and t[0][:1].isdigit() and z:
            idx[(z, t[0])][t[1]].add(pid)
else:
    bare_cty, norm_cty, norm_zip, bare_zip = (collections.defaultdict(set) for _ in range(4))
    for l in open(situs):
        k, z, pid, _ = l.rstrip('\n').split('\t')
        n, b = norm_key(k), bare_key(k)
        norm_cty[n].add(pid); bare_cty[b].add(pid)
        norm_zip[(n, z)].add(pid); bare_zip[(b, z)].add(pid)

with open(out, "w") as fh:
    for l in open(f"{sh}/unl.jsonl"):
        r = json.loads(l)
        if r['reason'] != 'unmatched':
            continue
        z, k = r['Zip'].strip(), raw_key(r)
        pid, basis, det = None, None, None
        if mode == "b":
            if not z:
                continue
            t = bare_key(k).split(' ', 1)
            if len(t) < 2 or not t[0][:1].isdigit() or len(t[1].replace(' ', '')) < 4:
                c['b:skip_short_or_no_number'] += 1
                continue
            streets = idx.get((z, t[0]), {})
            hits = [s for s in streets if edit1(s, t[1])]
            pids = set().union(*(streets[s] for s in hits)) if hits else set()
            if len(pids) == 1:
                pid, basis, det = next(iter(pids)), 'b:edit1-street', {"from": t[1], "to": hits[0]}
            elif pids:
                c['b:ambiguous'] += 1
            else:
                c['b:none'] += 1
        else:
            n, b = norm_key(k), bare_key(k)
            if not z:
                p = bare_cty.get(b, set())
                if len(p) == 1:
                    pid, basis = next(iter(p)), 'c:no-zip-bare'
                else:
                    c['c:no-zip-' + ('ambiguous' if p else 'none')] += 1
            else:
                for key, cty in ((n, norm_cty), (b, bare_cty)):
                    p = cty.get(key, set())
                    if len(p) == 1:
                        pid, basis = next(iter(p)), 'c:other-zip'
                        break
                    if p:
                        c['c:other-zip-ambiguous'] += 1
                        break
                else:
                    c['c:other-zip-none'] += 1
        if pid:
            c[basis] += 1
            fh.write(json.dumps({"ap": r['A/P #'], "pid": pid, "basis": basis, "applicant": r['applicant'], "detail": det}) + "\n")
print(json.dumps(dict(sorted(c.items()))))
