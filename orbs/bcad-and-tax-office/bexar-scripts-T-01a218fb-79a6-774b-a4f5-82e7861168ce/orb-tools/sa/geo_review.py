"""Per-bucket review for geo.py links. Prints, for each bucket, a seed-188 sample (20 for the four named buckets,
10 for the rest) with the permit address, the linked parcel's situs addresses and owner; splits
earlier_rule_rejected by the earlier rule(s) that linked the row; applies the no-ZIP street filter (parcel situs
street token set must equal the permit street's).
Usage: geo_review.py <sa-work> <situs.tsv> <bcad-parcels.jsonl> <geo links.jsonl> <out-dir>"""
import collections, glob, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, road  # noqa: E402

w, situs, parf, lf, od = sys.argv[1:6]
L = [json.loads(l) for l in open(lf)]
need = {y['pid'] for y in L}
sit = collections.defaultdict(list)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    if pid in need:
        sit[pid].append(f"{k} {z}")
own = {}
for l in open(parf):
    a = json.loads(l)['attributes']
    if str(a['PropID']) in need:
        own[str(a['PropID'])] = ((a.get('Owner_Name') or '').strip(), (a.get('Situs') or '').strip())
er = collections.defaultdict(set)
for f in glob.glob(f"{w}/links_*.jsonl"):
    rule = os.path.basename(f)[6:-6]
    for l in open(f):
        y = json.loads(l); er[y['ap']].add(f"{rule}:{y['basis']}")


def tok(s):
    return frozenset((road(s) or s).split())


def street_ok(y):
    st = y['key'].split(' ', 1)[1]
    return any(tok(bare_key(s.rsplit(' ', 1)[0]).split(' ', 1)[-1]) == tok(st) for s in sit[y['pid']])


out = {"earlier_rule_rejected_by_rule": dict(collections.Counter(
    '+'.join(sorted(er[y['ap']])) for y in L if y['bucket'] == 'earlier_rule_rejected').most_common())}
nz = [y for y in L if y['bucket'] == 'never_linked:no_zip']
out['no_zip_street_filter'] = {"links": len(nz), "kept": sum(map(street_ok, nz))}
for y in L:
    y['street_ok'] = street_ok(y)
json.dump(L, open(f"{od}/links_annot.json", 'w'))
BIG = {'ambiguous_in_188', 'earlier_rule_rejected', 'never_linked:no_zip', 'never_linked:street_missing_countywide'}
by = collections.defaultdict(list)
for y in L:
    if y['bucket'] == 'never_linked:no_zip' and not y['street_ok']:
        continue
    by[y['bucket']].append(y)
with open(f"{od}/review_sample.txt", 'w') as fh:
    for b in sorted(by):
        n = 20 if b in BIG else 10
        fh.write(f"== {b} ({len(by[b])} links)\n")
        for y in random.Random(188).sample(by[b], min(n, len(by[b]))):
            fh.write(f"{y['ap']} | {y['key']} {y['zip']} -> {y['pid']} | situs {sit[y['pid']][:3]} | owner {own.get(y['pid'], ('',))[0][:30]}"
                     f" | street_ok {y['street_ok']} | FP {y['first_permit']}\n")
print(json.dumps(out, indent=1))
