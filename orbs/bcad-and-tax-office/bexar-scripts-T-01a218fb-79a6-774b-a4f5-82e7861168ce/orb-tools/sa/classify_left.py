"""Idea 5: classify every still-unlinked SA legacy permit (after #188, c, a-nozip, e) into one bucket, first match wins:
keyword flags (ROW/street work, sign, utility/temporary power, demolished, tree, temporary structure),
then address evidence (ambiguous; number exists on the street in COSA or situs but zip/candidate conflict;
street known but number absent; street absent; no street number with or without a Loc address).
Usage: classify_left.py <remaining_rows.jsonl> <situs.tsv> <cosa_pid.tsv>  -> JSON counts"""
import collections, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, raw_key  # noqa: E402

rem, situs, cp = sys.argv[1:4]
known = collections.defaultdict(set)
for l in open(situs):
    t = bare_key(l.split('\t')[0]).split(' ', 1)
    if len(t) == 2 and t[0].isdigit():
        known[t[1]].add(t[0])
    elif t:
        known.setdefault(' '.join(t), set())
for l in open(cp):
    name, n, _, _ = l.split('\t')
    known[name].add(n)
FLAGS = [
    ('right-of-way / street work', re.compile(r"\b(ROW|R O W|RIGHT OF WAY|SIDEWALK|STREET ?LIGHTS?|TRAFFIC|SIGNALS?|MEDIAN|BRIDGE|CROSSWALK|CURB|ALLEY|INTERSECTION)\b")),
    ('sign / billboard', re.compile(r"\b(SIGNS?|BILLBOARDS?|MONUMENT SIGN|MARQUEE)\b")),
    ('utility / temporary power', re.compile(r"\b(CPS|SAWS|AT ?& ?T|SWBT|TIME WARNER|GRANDE|POLES?|METERS?|TRANSFORMER|TEMP(?:ORARY)? (?:POWER|POLE|SERVICE)|T ?POLE|CELL TOWER|ANTENNAS?|TOWERS?|LIFT STATION|SUBSTATION)\b")),
    ('demolished', re.compile(r"\bDEMO(?:ED|LISHED|LITION)?\b")),
    ('temporary structure / event', re.compile(r"\b(TRAILERS?|BOOTHS?|TENTS?|CARNIVAL|FIREWORKS?|KIOSK|CONSTRUCTION OFFICE)\b")),
]
c, tot = collections.Counter(), collections.Counter()
for l in open(rem):
    r = json.loads(l)
    text = ' '.join(str(r.get(k, '')) for k in ('Loc', 'A/P Name', 'Str Name')).upper().replace('.', ' ')
    b = 'tree permit' if r['A/P Type'].strip() == 'TREEPERM' else ('demolished' if r['A/P Type'].strip() == 'DEMO' else None)
    for name, rx in FLAGS:
        if not b and rx.search(text):
            b = name
    if not b:
        if r['_g'] == 'ambiguous':
            b = 'ambiguous: several BCAD properties share the address'
        elif r['_g'] == 'no-number':
            b = 'no street number, Loc has an address' if re.search(r"\b\d{1,6}\s+[A-Z]", r['Loc'].upper()) else 'no street number, no address anywhere'
        else:
            t = bare_key(raw_key(r)).split(' ', 1)
            if len(t) == 2 and t[1] in known:
                b = ('number exists on the street, zip or candidate conflict' if t[0] in known[t[1]]
                     else 'street known, number not in BCAD or COSA (new, replatted, demolished or typo)')
            else:
                b = 'street not in BCAD or COSA (renamed, misspelled, outside city)'
    c[b] += 1
    tot[r['_g']] += 1
n = sum(c.values())
print(json.dumps({"total": n, "by_group": tot, "buckets": {k: [v, round(100 * v / n, 1)] for k, v in c.most_common()}}, indent=1))
