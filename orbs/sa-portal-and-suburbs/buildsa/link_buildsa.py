"""Link BuildSA CSV rows to BCAD property IDs and count first-permit properties against a published group.
Same key(), bare(), NONPERMIT and record filters as the laptop's buildsa_estimate.py; the index is the County
group's situs (prop_id), and "published" is the given group's permit numbers and property request_identifiers.
Usage: python -I link_buildsa.py <estimate.py> <situs.parquet> <pi.parquet> <property.parquet> <out_dir> <csv>...
"""
import csv, json, re, sys, collections, duckdb
est, situs, pi, prop, out, *files = sys.argv[1:]
src = open(est).read()
exec(src.split("addr = pq.read_table")[0])
idx = collections.defaultdict(set); bidx = collections.defaultdict(set)
for pid, u in duckdb.sql(f"select prop_id, unnormalized_address from '{situs}'").fetchall():
    k = key(u)
    if k: idx[k].add(pid); bidx[bare(k)].add(pid)
pubn = {r[0] for r in duckdb.sql(f"select distinct permit_number from '{pi}'").fetchall()}
pubp = {r[0] for r in duckdb.sql(f"select distinct request_identifier from '{prop}'").fetchall()}
NONPERMIT = re.compile(r'Application|Complaint|Investigation|Request|Inquiry|Verification|Contact Information|Board of Adjustment|Zoning|Plat|Determination|Bond|Case|Renewal|Extension|Periodic|Tag', re.I)
s = collections.Counter(); links = []; seen = set(); allp = set(); newp = set()
for f in files:
    for r in csv.DictReader(open(f, encoding='utf-8-sig', errors='replace')):
        n = (r.get('Record Number') or '').strip()
        if not n or n in seen: continue
        seen.add(n); s['records'] += 1
        if 'TMP' in n: s['tmp'] += 1; continue
        if n in pubn: s['already_published'] += 1; continue
        t = r.get('Record Type') or ''
        if NONPERMIT.search(t): s['application_or_case'] += 1; continue
        if re.match(r'^\d+-\d+$', n): s['converted_hansen_copy'] += 1; continue
        s['candidate_permits'] += 1
        k = key(r.get('Address')); ps = idx.get(k) if k else None; rule = 'address_situs'
        if not ps and k:
            ps = bidx.get(bare(k)); rule = 'address_situs_bare'
        if not ps: s['unlinked'] += 1; continue
        if len(ps) > 1: s['ambiguous'] += 1; continue
        p = next(iter(ps)); s['linked'] += 1; allp.add(p)
        first = p not in pubp
        if first: newp.add(p)
        links.append({'ap_number': n, 'bcad_prop_id': p, 'rule': rule, 'record_type': t, 'date': r.get('Date', ''), 'status': r.get('Status', ''), 'address': r.get('Address', ''), 'first_permit_property': first})
s['linked_properties'] = len(allp); s['first_permit_properties'] = len(newp)
# Rough in-scope view: the part-5 build also drops garage sales and certificates of occupancy (its scope is authoritative).
OUT_SCOPE = re.compile(r'Garage Sale|Certificate of Occupancy', re.I)
ins = [l for l in links if not OUT_SCOPE.search(l['record_type'])]
s['linked_excl_garage_co'] = len(ins); s['first_permit_properties_excl_garage_co'] = len({l['bcad_prop_id'] for l in ins if l['first_permit_property']})
if links:
    w = csv.DictWriter(open(f'{out}/links.csv', 'w', newline=''), fieldnames=list(links[0])); w.writeheader(); w.writerows(links)
open(f'{out}/first_permit_property_ids.csv', 'w').write('bcad_prop_id\n' + '\n'.join(sorted(newp)) + '\n')
print(json.dumps(s))
