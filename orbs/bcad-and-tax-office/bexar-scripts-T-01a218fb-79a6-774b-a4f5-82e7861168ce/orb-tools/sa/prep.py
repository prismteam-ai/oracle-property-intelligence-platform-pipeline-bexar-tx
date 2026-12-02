"""Shared, read-only inputs for the candidate rules and the precision check.
Usage: prep.py <rows.jsonl> <results188.jsonl> <bcad-parcels.jsonl> <situs.tsv> <out-dir>
Writes: unl.jsonl (unmatched + ambiguous rows), links_base.jsonl (rules 1+2 links),
applicants.json (applicant -> permit count), owners.tsv (pid, owner surname or '', is_person, zip)."""
import collections, json, os, re, sys

rows, res, parcels, situs, out = sys.argv[1:6]
os.makedirs(out, exist_ok=True)
F = ('A/P #', 'A/P Type', 'Str#', 'PreDir', 'Str Name', 'Suffix', 'PostDir', 'Zip', 'Loc', 'Res/Com', 'Primary Applicant', 'Iss. Date')
app = collections.Counter()
with open(f"{out}/unl.jsonl", "w") as u, open(f"{out}/links_base.jsonl", "w") as lb, open(f"{out}/links_188new.jsonl", "w") as ln:
    for a, b in zip(open(rows), open(res)):
        r, x = json.loads(a), json.loads(b)
        ap_ = ' '.join(r['Primary Applicant'].upper().split())
        app[ap_] += 1
        if x['basis'] in ('street+zip', 'street-unique-no-zip'):
            lb.write(json.dumps({"ap": x['ap'], "pid": x['cands'][0], "basis": x['basis'], "applicant": ap_}) + "\n")
        elif x['basis']:
            ln.write(json.dumps({"ap": x['ap'], "pid": x['cands'][0], "basis": x['basis'], "applicant": ap_}) + "\n")
        elif x['reason'] == 'unmatched' or x['reason'].startswith('ambiguous'):
            o = {k: r[k] for k in F}
            o.update(reason=x['reason'], cands=x['cands'], applicant=ap_)
            u.write(json.dumps(o) + "\n")
json.dump(app, open(f"{out}/applicants.json", "w"))
ORG = re.compile(r"\b(LLC|L L C|INC|CORP|CORPORATION|CO|COMPANY|LTD|LP|L P|TRUST|TRUSTEE|TR|ESTATE|CITY|COUNTY|STATE|"
                 r"ISD|SCHOOL|CHURCH|BANK|ASSOC|ASSOCIATION|PARTNERS|PARTNERSHIP|HOMES|PROPERTIES|INVESTMENTS|HOLDINGS|"
                 r"FUND|MINISTRIES|DISTRICT|AUTHORITY|HOUSING|DEVELOPMENT|APARTMENTS|VENTURES|GROUP|USA|US|TEXAS|"
                 r"FOUNDATION|BAPTIST|CATHOLIC|ARCHDIOCESE|SAWS|CPS|HOA|OWNERS|CONDOMINIUM|COUNCIL)\b")
zipof = {}
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    zipof.setdefault(pid, z)
n = 0
with open(f"{out}/owners.tsv", "w") as f:
    for l in open(parcels):
        a = json.loads(l)["attributes"]
        pid = a.get("PropID")
        if not pid or pid <= 0:
            continue
        name = ' '.join((a.get("Owner_Name") or '').upper().replace(',', ' ').split())
        person = bool(name) and not ORG.search(name) and not any(ch.isdigit() for ch in name)
        last = name.split()[0] if person else ''
        f.write(f"{pid}\t{last}\t{int(person)}\t{zipof.get(str(pid), (a.get('zip') or '').strip())}\n"); n += 1
print(json.dumps({"applicants": len(app), "owners": n}))
