"""#196 dropped accounts: per permit, does the point (open-data X/Y, else COSA address points in one parcel) land on the
SAME dropped account, and does the address equal that account's primary situs? Writes restorable permits.
Usage: restore196.py <out> <retired-196-permits.jsonl.gz> <etj_links.jsonl> <cosa_pid.tsv> <bcad-parcels.jsonl> <staged first-permit ids>"""
import collections, gzip, json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key
od, rf, etjf, cosap, pf, stagedf = sys.argv[1:7]
staged = set(open(stagedf).read().split())
xy = {json.loads(l)['ap']: json.loads(l)['pid'] for l in open(etjf)}
pts = collections.defaultdict(set)
for l in open(cosap):
    name, n, pid, _ = l.rstrip('\n').split('\t'); pts[(n, name)].add(pid)
R = [json.loads(l) for l in gzip.open(rf)]
olds = {str(r['retired_parcel_identifier']) for r in R}
prim = {}
for l in open(pf):
    a = json.loads(l)['attributes']
    if str(a['PropID']) in olds:
        prim[str(a['PropID'])] = bare_key((a.get('Situs') or '').split(',')[0].strip())
c, ok = collections.Counter(), []
for r in R:
    pn, old = r['permit_number'], str(r['retired_parcel_identifier'])
    addr = bare_key((r.get('address_text') or '').split(',')[0].strip())
    t = tuple(addr.split(' ', 1))
    how = 'opendata-xy' if pn in xy else 'cosa-point'
    h = {xy[pn]} if pn in xy else (pts.get(t, set()) if len(t) == 2 and addr[:1].isdigit() else set())
    if h != {old}:
        c[f'{how}:point_not_on_account'] += 1; continue
    if prim.get(old) != addr:
        c[f'{how}:address_not_primary'] += 1; continue
    c[f'{how}:restorable'] += 1; ok.append({"ap": pn, "pid": old, "address": addr, "point": how})
os.makedirs(od, exist_ok=True)
with open(f"{od}/restorable.jsonl", 'w') as fh:
    for y in ok: fh.write(json.dumps(y) + "\n")
P = {y['pid'] for y in ok}
print(json.dumps({"counts": dict(sorted(c.items())), "restorable_permits": len(ok), "accounts": len(P),
                  "accounts_also_in_staged_hidden": len(P & staged), "accounts_with_any_point_on_self": None}, indent=1))
for y in random.Random(188).sample(ok, 10): print(y)
