"""Part 4 precision proxies. TDHCA: linked property is a MobileHome in the County record (vs a random
property in the same zip). TWDB: the report's own well address equals the linked parcel's situs (vs control)."""
import json, collections, random, os, re, sys, math, pyarrow.parquet as pq
H = os.path.expanduser('~'); C5 = f'{H}/bexar-data/converted5/_work'
sys.path.insert(0, f'{H}/code/oracle-bexar-convert/bexar-convert/tracks/staged-sources/lib'); import linker
def wilson(k, n, z=1.96):
    if not n: return 'n/a'
    p = k / n; d = 1 + z*z/n; c = (p + z*z/(2*n)) / d; h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return f'{k}/{n} = {p*100:.1f}% [{(c-h)*100:.1f}, {(c+h)*100:.1f}]'
pr = pq.read_table(f'{H}/bexar-in/live/county4/property.parquet', columns=['parcel_identifier', 'property_type']).to_pydict()
ptype = dict(zip(pr['parcel_identifier'], pr['property_type']))
situs = collections.defaultdict(list); zip_of = {}
for l in open(f'{H}/bexar-data/atlas/county5/situs.tsv'):
    k, z, pid, _ = l.rstrip('\n').split('\t'); situs[pid].append(k)
    if z: zip_of.setdefault(pid, z)
byzip = collections.defaultdict(list)
for p, z in zip_of.items(): byzip[z].append(p)
links = [json.loads(l) for l in open(f'{C5}/staged-4/links.jsonl')]
rnd = random.Random(188)
# TDHCA
t = [r for r in links if r['source'] == 'tdhca-mh-installation']
mh = sum(ptype.get(r['pid']) == 'MobileHome' for r in t)
ctl = [rnd.choice(byzip[zip_of[r['pid']]]) for r in t if r['pid'] in zip_of]
print('TDHCA all links: County property_type MobileHome', wilson(mh, len(t)), '| same-zip control', wilson(sum(ptype.get(p) == 'MobileHome' for p in ctl), len(ctl)))
tb = collections.Counter(r['rule'] for r in t)
for rule in tb:
    s = [r for r in t if r['rule'] == rule]; print('   ', rule, wilson(sum(ptype.get(r['pid']) == 'MobileHome' for r in s), len(s)))
pt = collections.Counter(ptype.get(r['pid']) for r in t); print('    property_type of linked', pt.most_common(6))
# TWDB
rows = {f"TWDB-{json.loads(l)['well_report_tracking_number']}": json.loads(l) for l in open(f'{H}/bexar-in/part4/twdb/x/twdb-water-wells-links.jsonl')}
def k(a):
    sk = linker.street_key(a); return linker.situs_link.addr_norm.norm(sk[0]) if sk and sk[1] else None
w = [r for r in links if r['source'] == 'twdb-well-report']
judge = [(r, k(rows[r['key']]['record']['WellAddress1'])) for r in w]
judge = [(r, a) for r, a in judge if a]
ok = sum(a in {linker.situs_link.addr_norm.norm(s) for s in situs[r['pid']]} for r, a in judge)
c_ok = 0; c_n = 0
for r, a in judge:
    if r['pid'] in zip_of:
        c = rnd.choice(byzip[zip_of[r['pid']]]); c_n += 1; c_ok += a in {linker.situs_link.addr_norm.norm(s) for s in situs[c]}
print('TWDB: well address (house no.) equals linked parcel situs', wilson(ok, len(judge)), 'of', len(w), '| control', wilson(c_ok, c_n))
same_num = sum(a.split()[0] in {s.split()[0] for s in situs[r['pid']] if s[:1].isdigit()} for r, a in judge)
print('TWDB: same house number on linked situs', wilson(same_num, len(judge)))
for src in ('cosa-row', 'cosa-demolition', 'olmos-park-mgo-fees', 'balcones-heights-packet', 'china-grove-report', 'universal-city-smartgov'):
    print(src, dict(collections.Counter(r['rule'] for r in links if r['source'] == src)))
