"""Keep retired-ID relinks whose address equals the PRIMARY situs (BCAD_Parcels Situs street part) of the new parcel.
Usage: retired_primary.py <relinks.jsonl> <bcad-parcels.jsonl> <out-dir>"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key
rf, pf, od = sys.argv[1:4]
L = [json.loads(l) for l in open(rf)]
want = {y['new_pid'] for y in L}
prim = {}
for l in open(pf):
    a = json.loads(l)['attributes']
    p = str(a['PropID'])
    if p in want:
        prim[p] = bare_key((a.get('Situs') or '').split(',')[0].strip())
K = [y for y in L if prim.get(y['new_pid']) == y['address']]
os.makedirs(od, exist_ok=True)
with open(f"{od}/relinks.jsonl", 'w') as fh:
    for y in sorted(K, key=lambda y: (y['source'], y['ap'])):
        fh.write(json.dumps(y) + "\n")
fp = sorted({y['new_pid'] for y in K if y['first_permit']}, key=int)
open(f"{od}/first-permit-prop-ids.txt", 'w').write('\n'.join(fp) + '\n')
by = lambda s: [y for y in K if y['source'] == s]
out = {"kept_permits": len(K), "dropped_secondary_situs": len(L) - len(K),
       "first_permit_properties": len(fp),
       "by_source": {s: {"permits": len(by(s)), "properties": len({y['new_pid'] for y in by(s)}),
                         "first_permit": len({y['new_pid'] for y in by(s) if y['first_permit']})} for s in ('demo', 'legacy')},
       "1692309_kept": any(y['ap'] == '1692309' for y in K)}
json.dump(out, open(f"{od}/counts.json", 'w'), indent=1); print(json.dumps(out, indent=1))
