"""Rule (d): resolve #188-ambiguous rows to exactly one candidate property.
  d:unit   the unit in Loc (SUITE:132, BLDG:D, APT 5 ...) equals the BCAD UnitNumber, or a UNIT/BLDG/STE/APT
           token in the BCAD legal description, of exactly one candidate.
  d:owner  (only when d:unit does not fire) the applicant surname equals the owner surname of exactly one
           candidate. Circular with the owner-name precision check; report counts only.
Usage: rules_d.py <shared-dir> <cand_info.tsv> <out.jsonl>  -> counts on stdout"""
import collections, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from addr import surname  # noqa: E402

sh, info, out = sys.argv[1:4]
UNIT = re.compile(r"\b(?:SUITE|STE|APT|APTS|UNIT|BLDG|BUILDING|SPC|SPACE)\b\s*[:#]?\s*#?\s*([A-Z0-9][A-Z0-9-]*)|#\s*([A-Z0-9][A-Z0-9-]*)")


def units(s):
    return {(a or b).lstrip('0') or '0' for a, b in UNIT.findall(s.upper())}


cu = {}
for l in open(info):
    pid, un, lg, lg2 = l.rstrip('\n').split('\t')[:4]
    cu[pid] = ({un.upper().lstrip('0') or '0'} if un else set()) | units(lg + ' ' + lg2)
owner = {}
for l in open(f"{sh}/owners.tsv"):
    pid, last, person, z = l.rstrip('\n').split('\t')
    owner[pid] = last
c = collections.Counter()
with open(out, "w") as fh:
    for l in open(f"{sh}/unl.jsonl"):
        r = json.loads(l)
        if r['reason'] == 'unmatched':
            continue
        c['ambiguous'] += 1
        cands, basis, pick = r['cands'], None, None
        u = units(r['Loc'])
        if u:
            c['with_unit_in_loc'] += 1
            c['cands_with_capture'] += all(p in cu for p in cands)
            hit = [p for p in cands if cu.get(p, set()) & u]
            if len(hit) == 1:
                basis, pick = 'd:unit', hit[0]
            elif len(hit) > 1:
                c['unit_multi'] += 1
        if not basis:
            s = surname(r.get('applicant') or r.get('Primary Applicant', ''))
            if s:
                hit = [p for p in cands if owner.get(p) == s]
                if len(hit) == 1:
                    basis, pick = 'd:owner', hit[0]
        if basis:
            c[basis] += 1
            fh.write(json.dumps({"ap": r['A/P #'], "pid": pick, "basis": basis,
                                 "applicant": r.get('applicant', ''), "detail": sorted(u)}) + "\n")
print(json.dumps(c))
