"""Why do #188-unmatched rows fail? Classify a random sample (first matching class wins).
Usage: classify.py <shared-dir> <situs.tsv> <n> <seed> <out.jsonl>  -> shares on stdout"""
import collections, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, edit1, raw_key  # noqa: E402

sh, situs, n, seed, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
rows = [json.loads(l) for l in open(f"{sh}/unl.jsonl")]
rows = [r for r in rows if r['reason'] == 'unmatched']
smp = random.Random(seed).sample(rows, n)
num_street_zip = collections.defaultdict(set)   # (zip, number) -> bare streets
street_zip, street_cty, num_cty = set(), collections.defaultdict(set), collections.defaultdict(set)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    t = bare_key(k).split(' ', 1)
    if len(t) == 2 and t[0][:1].isdigit():
        num_street_zip[(z, t[0])].add(t[1]); street_zip.add((t[1], z)); street_cty[t[1]].add(z)
        num_cty[(t[0], t[1])].add(z)
UNIT = re.compile(r"\b(APT|APTS|UNIT|STE|SUITE|BLDG|LOT|SPC|SPACE|#)\b|#")
HWY = re.compile(r"\b(IH|I H|LOOP|US HWY|HWY|FM|SH|STATE HWY|INTERSTATE|PKWY 1604|1604|410|281|35|10)\b")
c = collections.Counter()
with open(out, "w") as fh:
    for r in smp:
        z, k = r['Zip'].strip(), raw_key(r)
        num, name = r['Str#'].strip(), bare_key(k).split(' ', 1)[-1] if ' ' in bare_key(k) else ''
        full = ' '.join([r['Str#'], r['Str Name'], r['Loc']]).upper()
        unit = bool(UNIT.search(full))
        c['(flag) unit/suite/bldg in Loc'] += unit
        if re.search(r"[A-Z]", num.upper()) or '-' in num or '/' in num or ' ' in num:
            cls = 'non-numeric house number (letter, range, fraction)'
        elif HWY.search(r['Str Name'].upper()):
            cls = 'highway / loop / frontage name'
        elif not num.isdigit():
            cls = 'malformed house number'
        elif z and any(edit1(s, name) for s in num_street_zip.get((z, num), ())):
            cls = 'typo in street name (edit distance 1, same zip+number)'
        elif z and any(s.replace(' ', '').replace('-', '') == name.replace(' ', '').replace('-', '')
                       for s in num_street_zip.get((z, num), ())):
            cls = 'spacing/hyphen variant'
        elif not z and (num, name) in num_cty:
            cls = 'missing zip (address exists, not unique)' if len(num_cty[(num, name)]) > 1 else 'missing zip (rule c fixes)'
        elif not z:
            cls = 'missing zip, address not in situs'
        elif (num, name) in num_cty:
            cls = 'wrong zip (address exists in another zip)'
        elif (name, z) in street_zip:
            cls = 'street in zip, house number not in BCAD situs'
        elif name in street_cty:
            cls = 'street elsewhere in county, not in this zip'
        else:
            cls = 'street not in BCAD situs (renamed, alias or misspelled)'
        c[cls] += 1
        fh.write(json.dumps({"ap": r['A/P #'], "key": k, "zip": z, "class": cls, "unit": unit}) + "\n")
print(json.dumps({k: [v, round(100 * v / n, 1)] for k, v in c.most_common()}, indent=1))
