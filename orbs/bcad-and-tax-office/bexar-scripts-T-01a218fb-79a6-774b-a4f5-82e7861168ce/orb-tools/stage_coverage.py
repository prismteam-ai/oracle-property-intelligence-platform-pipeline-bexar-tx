"""Stage first-permit links for Bexar coverage (staging only, nothing published).
Rules, in order; a property counts once, for the first rule that gives it a first permit:
  1 opendata-xy-hidden: open-data permit X/Y in exactly one parcel (etj_links.jsonl), the parcel is in the
    current County situs but not in the BCAD capture (hidden accounts), not in #199's permit group
  2 opendata-xy-etj: same, parcel captured with no city taxing unit (unincorporated)
  3 sa-demolition: DemolitionLocations/1 row whose PropID is in current situs, not in #199's group, and whose
    COSA address point (STNO + bare STNAME) lies in that parcel or whose address equals its situs key
Rules 1-2 keep only property-improvement types (no signs, banners, garage sales, trees) and only permits
absent from #199; permits #199 already holds on a different property go to the mislink review list instead
(all areas). Writes <out>/links-<rule>.jsonl.gz {ap_number, bcad_prop_id, rule}, mislink-review.jsonl.gz
{permit_number, xy_prop_id, prop_ids_in_199, permit_type, date, area}, and prints counts.
Usage: stage_coverage.py <out> <etj_links.jsonl> <permit_pids.tsv> <permit_pids_199.txt> <situs.tsv>
       <demo rows.jsonl> <cosa_pid.tsv>"""
import collections, gzip, json, os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sa'))
from addr import bare_key  # noqa: E402

od, etjf, ppf, havef, situs, demof, cosap = sys.argv[1:8]
have = set(open(havef).read().split())
in199 = {}
for l in open(ppf):
    pn, pids = l.rstrip('\n').split('\t')
    in199[pn] = pids
sk = collections.defaultdict(set)
for l in open(situs):
    k, z, pid, _ = l.rstrip('\n').split('\t')
    sk[pid].add(bare_key(k))
BAD = re.compile(r'Sign|Banner|Garage Sale|Tree|Billboard|Event|Feather|Weekend|Temporary', re.I)
AREA = {'NOT_IN_BCAD_CAPTURE': 'opendata-xy-hidden', 'UNINCORPORATED': 'opendata-xy-etj'}
links = collections.defaultdict(list)
review, c = [], collections.Counter()
for l in open(etjf):
    y = json.loads(l)
    if y['pid'] in have or BAD.search(y['type'] or ''):
        continue
    if y['ap'] in in199:
        review.append({"permit_number": y['ap'], "xy_prop_id": y['pid'], "prop_ids_in_199": in199[y['ap']].split(','),
                       "permit_type": y['type'], "date": y['date'], "area": y['area']})
        continue
    rule = AREA.get(y['area'])
    if not rule:
        c[f"skip_area:{y['area']}"] += 1; continue
    if y['pid'] not in sk:
        c[f'{rule}:not_in_situs'] += 1; continue
    links[rule].append((y['ap'], y['pid']))
pts = collections.defaultdict(set)
for l in open(cosap):
    name, n, pid, _ = l.rstrip('\n').split('\t')
    pts[(n, name)].add(pid)
for l in open(demof):
    a = json.loads(l)['attributes']
    pid = str(a.get('PropID') or '').strip()
    if not pid or pid in ('0', '-1') or pid in have:
        continue
    if pid not in sk:
        c['sa-demolition:not_in_situs'] += 1; continue
    k = bare_key(f"{a.get('STNO') or ''} {a.get('STNAME') or ''}".strip())
    t = tuple(k.split(' ', 1))
    if (len(t) == 2 and pid in pts.get(t, ())) or k in sk[pid]:
        links['sa-demolition'].append((str(a['APNO']).strip(), pid))
    else:
        c['sa-demolition:no_agreement'] += 1
os.makedirs(od, exist_ok=True)
seen, out = set(), {"counts": dict(c), "rules": {}}
for rule in ('opendata-xy-hidden', 'opendata-xy-etj', 'sa-demolition'):
    L = sorted(set(links[rule]))
    with gzip.GzipFile(f"{od}/links-{rule}.jsonl.gz", 'wb', mtime=0) as fh:
        for ap, pid in L:
            fh.write((json.dumps({"ap_number": ap, "bcad_prop_id": pid, "rule": rule}) + "\n").encode())
    props = {p for _, p in L}
    out["rules"][rule] = {"permits": len(L), "properties": len(props), "first_permit_properties_dedup": len(props - seen)}
    seen |= props
with gzip.GzipFile(f"{od}/mislink-review.jsonl.gz", 'wb', mtime=0) as fh:
    for r in sorted(review, key=lambda r: r['permit_number']):
        fh.write((json.dumps(r) + "\n").encode())
open(f"{od}/first-permit-prop-ids.txt", 'w').write('\n'.join(sorted(seen, key=int)) + '\n')
out["first_permit_properties_total"] = len(seen)
out["mislink_review"] = {"permits": len(review), "by_area": dict(collections.Counter(r['area'] for r in review))}
print(json.dumps(out, indent=1))
