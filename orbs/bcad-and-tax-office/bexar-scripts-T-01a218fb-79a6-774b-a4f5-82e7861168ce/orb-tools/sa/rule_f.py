"""Idea 4: resolve #188-ambiguous rows when exactly one candidate is a real parcel. A candidate is NOT real when
  - its BCAD_Parcels owner is an owners/condo association, master or common-area holder, or
  - its capture (when captured) has use HOME OWNERS ASSOCIATION / EASEMENT LAND, a legal description with
    COMMON ELEMENT/AREA, MASTER FILE, GREENBELT, DRAINAGE, OPEN SPACE, ROW, EASEMENT or PRIVATE STREET,
    or zero land+improvement value.
Also reports a geometry check: whether a COSA point with the row's number and bare street lies in the pick.
Usage: rule_f.py <shared-dir> <cand_info.tsv> <parcels.jsonl> <cosa_pid.tsv> <out.jsonl>"""
import collections, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import bare_key, raw_key  # noqa: E402

sh, info, parcels, cp, out = sys.argv[1:6]
rows = [json.loads(l) for l in open(f"{sh}/unl.jsonl")]
rows = [r for r in rows if r['reason'] != 'unmatched']
cands = {p for r in rows for p in r['cands']}
OWN = re.compile(r"\b(HOMEOWNERS?|HOME OWNERS|OWNERS ASS\w*|ASSOCIATION|ASSN|ASSOC|CONDOMINIUM|CONDO|COUNCIL OF CO-OWNERS|"
                 r"COMMUNITY ASS\w*|POA|HOA|MASTER|COMMON AREA)\b")
LEG = re.compile(r"\b(COMMON ELEMENTS?|COMMON AREA|MASTER ?FILE|GREENBELT|GREEN BELT|DRAINAGE|OPEN SPACE|R ?O ?W|"
                 r"RIGHT OF WAY|EASEMENT|PRIVATE (?:STREET|ST|DRIVE|DR|ROAD))\b")
why = collections.defaultdict(set)
for l in open(parcels):
    i = l.find('"PropID": '); pid = l[i + 10:l.index(',', i)]
    if pid in cands:
        a = json.loads(l)['attributes']
        if OWN.search((a.get('Owner_Name') or '').upper()):
            why[pid].add('owner')
captured = set()
for l in open(info):
    pid, un, lg, lg2, use, roll, worth = l.rstrip('\n').split('\t')
    captured.add(pid)
    if use.upper() in ('HOME OWNERS ASSOCIATION', 'EASEMENT LAND'):
        why[pid].add('use')
    if LEG.search((lg + ' ' + lg2).upper()):
        why[pid].add('legal')
    if worth == '0':
        why[pid].add('zero-value')
pts = collections.defaultdict(set)
for l in open(cp):
    name, n, pid, z = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
c = collections.Counter()
with open(out, 'w') as fh:
    for r in rows:
        real = [p for p in r['cands'] if not why.get(p)]
        c['rows'] += 1
        if len(real) == 1 and len(r['cands']) > 1:
            pick = real[0]
            c['f:one-real'] += 1
            c['f:pick_fully_captured'] += all(p in captured for p in r['cands'])
            t = bare_key(raw_key(r)).split(' ', 1)
            g = pts.get((t[0], t[1])) if len(t) == 2 else None
            if g:
                c['geo_checkable'] += 1
                c['geo_agree'] += pick in g
                c['geo_point_in_other_cand'] += bool(g & (set(r['cands']) - {pick}))
            fh.write(json.dumps({"ap": r['A/P #'], "pid": pick, "basis": "f:one-real", "applicant": r.get('applicant', ''),
                                 "detail": sorted({w for p in r['cands'] for w in why.get(p, ())})}) + "\n")
        else:
            c['none_real' if not real else 'several_real'] += 1
print(json.dumps(c))
