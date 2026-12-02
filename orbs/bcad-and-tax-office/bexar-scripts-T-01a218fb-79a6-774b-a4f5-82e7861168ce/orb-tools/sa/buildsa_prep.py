"""Convert BuildSA 2a unlinked rows to the legacy row shape the SA rule scripts read.
A/P # = permit_number; Str# = leading number of street_key, Str Name = the rest (a trailing
"BEXAR COUNTY" is dropped); Res/Com from record_type: RESID / COMMER / TRADE (trade and other permits
that say neither). Writes <work>/shared/unl.jsonl and <work>/rows_full.jsonl; prints class counts.
Usage: buildsa_prep.py <buildsa-2a-unlinked.jsonl.gz> <work-dir>"""
import collections, gzip, json, os, re, sys

src, w = sys.argv[1:3]
RESID = ('Residential', 'Re-Roof', 'Home Addition', 'Manufactured Home', 'Swimming Pool', 'Carport',
         'Foundation Repair', 'Solar', 'Garage', 'Patio', 'Deck')
COMMER = ('Commercial', 'Annual Maintenance', 'Sign', 'Billboard', 'Multi-Family', 'Multifamily')


def cls(t):
    if any(w_ in t for w_ in ('Commercial',)) or t.startswith(COMMER):
        return 'COMMER'
    return 'RESID' if t.startswith(RESID) or 'Residential' in t else 'TRADE'


os.makedirs(f"{w}/shared", exist_ok=True)
c = collections.Counter()
with gzip.open(src, 'rt') as fi, open(f"{w}/shared/unl.jsonl", 'w') as fu, open(f"{w}/rows_full.jsonl", 'w') as ff:
    for l in fi:
        x = json.loads(l)
        k = re.sub(r'\s+BEXAR COUNTY$', '', (x['street_key'] or '').strip())
        t = k.split(' ', 1)
        num, name = (t[0], t[1] if len(t) > 1 else '') if t[0][:1].isdigit() else ('', k)
        rc = cls(x['record_type'] or '')
        r = {"A/P #": x['permit_number'], "A/P Type": x['record_type'], "Str#": num, "PreDir": "", "Str Name": name,
             "Suffix": "", "PostDir": "", "Zip": x['zip'] or '', "Loc": "", "Res/Com": rc, "Parcel": "",
             "Primary Applicant": "", "Iss. Date": x['date'], "reason": x['unlink_reason'], "cands": x['candidates'],
             "applicant": x.get('project_name') or ''}
        fu.write(json.dumps(r) + "\n"); ff.write(json.dumps(r) + "\n")
        c[(x['unlink_reason'], rc)] += 1
print(json.dumps({f"{a}/{b}": v for (a, b), v in sorted(c.items())}, indent=1))
