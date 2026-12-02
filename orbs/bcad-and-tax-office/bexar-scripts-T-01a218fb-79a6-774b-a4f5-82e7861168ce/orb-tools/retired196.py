"""#196 dropped-as-retired accounts: relink their permits to ONE current BCAD parcel where the point and the
address agree, address equal to the parcel's PRIMARY situs (BCAD_Parcels Situs street, bare key).
Point: open-data X/Y point-in-parcel result for the permit number (etj_links.jsonl, single-parcel hits),
else COSA address points for the address's number + bare street, all inside exactly one parcel (cosa_pid.tsv).
New parcel must be in current situs and differ from the retired one. Permits #199 already holds are counted
and skipped. First-permit = new parcel not in #199's group; also reported net of earlier staged sets.
Usage: retired196.py <out> <retired-196-permits.jsonl.gz> <etj_links.jsonl> <cosa_pid.tsv> <bcad-parcels.jsonl>
       <situs.tsv> <permit_pids.tsv> <permit_pids_199.txt> <earlier first-permit-prop-ids.txt>...
"""
import collections, gzip, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key  # noqa: E402

od, rf, etjf, cosap, pf, situs, ppf, havef, *earlier = sys.argv[1:]
have = set(open(havef).read().split())
prev = set().union(*(set(open(f).read().split()) for f in earlier)) if earlier else set()
cur = {l.split('\t')[2] for l in open(situs)}
in199 = {l.split('\t')[0] for l in open(ppf)}
xy = {}
for l in open(etjf):
    y = json.loads(l); xy[y['ap']] = y['pid']
pts = collections.defaultdict(set)
for l in open(cosap):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
prim = {}
for l in open(pf):
    a = json.loads(l)['attributes']
    if a['PropID'] is not None and a['PropID'] > 0:
        prim[str(a['PropID'])] = bare_key((a.get('Situs') or '').split(',')[0].strip())
c, out = collections.Counter(), []
for l in gzip.open(rf):
    r = json.loads(l)
    c['permits'] += 1
    pn, old = r['permit_number'], str(r['retired_parcel_identifier'])
    if pn in in199:
        c['already_in_199'] += 1; continue
    addr = bare_key((r.get('address_text') or '').split(',')[0].strip())
    t = tuple(addr.split(' ', 1))
    if len(t) != 2 or not addr[:1].isdigit():
        c['no_address'] += 1; continue
    if pn in xy:
        hit, how = {xy[pn]}, 'opendata-xy'
    else:
        hit, how = pts.get(t, set()), 'cosa-point'
    if len(hit) != 1:
        c[f'{how}:point_{"none" if not hit else "multi"}'] += 1; continue
    new = next(iter(hit))
    if new == old or new not in cur:
        c[f'{how}:not_current'] += 1; continue
    if prim.get(new) != addr:
        c[f'{how}:address_not_primary_situs'] += 1; continue
    c[f'{how}:agree'] += 1
    out.append({"source": "196-retired", "ap": pn, "old_pid": old, "new_pid": new, "address": addr, "point": how,
                "first_permit": new not in have})
os.makedirs(od, exist_ok=True)
with open(f"{od}/relinks.jsonl", 'w') as fh:
    for y in sorted(out, key=lambda y: y['ap']):
        fh.write(json.dumps(y) + "\n")
fp = sorted({y['new_pid'] for y in out if y['first_permit']}, key=int)
open(f"{od}/first-permit-prop-ids.txt", 'w').write('\n'.join(fp) + ('\n' if fp else ''))
res = {"counts": dict(sorted(c.items())), "relinked_permits": len(out), "properties": len({y['new_pid'] for y in out}),
       "first_permit_properties": len(fp), "first_permit_not_in_earlier_staged": len(set(fp) - prev),
       "retired_accounts_relinked": len({y['old_pid'] for y in out})}
json.dump(res, open(f"{od}/counts.json", 'w'), indent=1)
print(json.dumps(res, indent=1))
