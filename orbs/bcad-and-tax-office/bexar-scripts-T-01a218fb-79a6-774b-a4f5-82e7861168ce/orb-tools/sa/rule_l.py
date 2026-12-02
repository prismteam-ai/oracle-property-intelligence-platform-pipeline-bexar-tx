"""Idea 3, permits without a street number (#188 'no-street-number'):
  l:parcelkey  the row's Parcel column is a COSA ParcelKey; COSA Parcel maps it to BCADParcelID (must be in situs).
  l:loc-*      the Loc text holds an address ("3800 SW MILITARY BLDG:69"); parse number + street, then
               #188 no-zip rules (l:loc-188), else bare key unique in county (l:loc-bare), else COSA points
               with that number + bare street inside exactly one parcel (l:loc-cosa).
Writes one link per row (parcelkey wins) and prints counts plus the agreement of the two sources where both fire.
Usage: rule_l.py <remaining_rows.jsonl> <situs.tsv> <cosa-parcelkey.jsonl> <cosa_pid.tsv> <out.jsonl>"""
import collections, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import Situs, bare_key, link188  # noqa: E402

rem, situs, pkf, cp, out = sys.argv[1:6]
S = Situs(situs)
bare_cty = collections.defaultdict(set)
for (k, z), p in S.bare.items():
    bare_cty[k] |= p
pk = {}
for l in open(pkf):
    a = json.loads(l)
    if a.get('BCADParcelID'):
        pk[str(a['ParcelKey'])] = str(a['BCADParcelID'])
pts = collections.defaultdict(set)
for l in open(cp):
    name, n, pid, z = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
UNIT = re.compile(r"\b(?:BLDG|BUILDING|SUITE|STE|APT|UNIT|LOT|SPC|SPACE)\s*[:#]?\s*[A-Z0-9-]*|#\s*[A-Z0-9-]+")
ADDR = re.compile(r"\b(\d{1,6})\s+((?:[NSEW]{1,2}\s+)?[A-Z][A-Z0-9 .'/-]*?)\s*(?=\(|,|:|;|\bFOR\b|\bAND\b|&|$)")


def loc_addr(loc):
    s = UNIT.sub(' ', loc.upper().replace('\n', ' '))
    m = ADDR.search(' '.join(s.split()))
    return (m[1], m[2].strip()) if m else None


c = collections.Counter()
with open(out, 'w') as fh:
    for l in open(rem):
        r = json.loads(l)
        if r['_g'] != 'no-number':
            continue
        c['rows'] += 1
        p = str(r['Parcel']).strip()
        a = pk.get(p) if p else None
        a = a if a in S.pid_zip else None
        c['parcel_filled'] += bool(p); c['parcelkey_resolved'] += bool(pk.get(p)); c['l:parcelkey'] += bool(a)
        b, basis = None, None
        la = loc_addr(r['Loc'])
        if la:
            c['loc_address'] += 1
            row = {'Str#': la[0], 'PreDir': '', 'Str Name': la[1], 'Suffix': '', 'PostDir': '', 'Zip': ''}
            bs, _, cand = link188(row, S)
            k = bare_key(f"{la[0]} {la[1]}")
            if bs:
                b, basis = cand[0], 'l:loc-188'
            elif len(bare_cty.get(k, ())) == 1:
                b, basis = next(iter(bare_cty[k])), 'l:loc-bare'
            else:
                t = k.split(' ', 1)
                g = pts.get((t[0], t[1])) if len(t) == 2 else None
                if g and len(g) == 1:
                    b, basis = next(iter(g)), 'l:loc-cosa'
            if basis:
                c[basis] += 1
        if a and b:
            c['both'] += 1; c['both_agree'] += a == b
        pick, pb = (a, 'l:parcelkey') if a else (b, basis)
        if pick:
            c['linked'] += 1
            fh.write(json.dumps({"ap": r['A/P #'], "pid": pick, "basis": pb, "applicant": r.get('Primary Applicant', ''),
                                 "detail": {"parcelkey_pid": a, "loc_pid": b, "loc": la}}) + "\n")
print(json.dumps(c))
