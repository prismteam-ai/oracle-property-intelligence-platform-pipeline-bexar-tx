"""Link Fair Oaks Ranch permits to BCAD situs (zip 78015/78006 only)."""
import sys, json, re, collections, random
sys.path.insert(0, sys.argv[1])
import duckdb, addrmatch as M

con = duckdb.connect('/tmp/bexar/bx.duckdb', read_only=True)
idx = {}
for pid, addr, zipc, a, b, subd, legal in con.sql(
        "select pid, addr, zip, in202, inp5, p.subdivision, p.property_legal_description_text from props join '/tmp/bexar/atlas/c_property.parquet' p on p.parcel_identifier=pid "
        "where zip in ('78015','78006') and addr is not null").fetchall():
    n = M.norm(addr)
    if n: idx.setdefault((n[0], n[1]), []).append((pid, n[2], zipc, addr, a, b, subd, legal))

UNIT = re.compile(r'^(?:[A-Z]{1,4}-?\d{0,2}[A-Z]?|\d{1,3}|CONDO)$')
SUFFIX_WORDS = set(M.SUF)
out, why = [], collections.Counter()
seen = set()
for l in open(sys.argv[2]):
    r = json.loads(l)
    if r['permit'] in seen: why['dup_permit_row'] += 1; continue
    seen.add(r['permit'])
    p = (r.get('property') or '').upper().split()
    unit = None
    if len(p) > 2 and UNIT.match(p[-1]) and p[-1] not in SUFFIX_WORDS:
        unit = p[-1]; p = p[:-1]
    addr = ' '.join(p)
    n = M.norm(addr)
    if not n: why['unparsable'] += 1; out.append(dict(r, pid=None, rule='unparsable')); continue
    c = idx.get((n[0], n[1]), [])
    if n[2] and len({x[0] for x in c}) > 1:
        c = [x for x in c if x[1] == n[2]] or c
    pids = {x[0] for x in c}
    if len(pids) != 1:
        rule = 'no_match' if not pids else 'ambiguous'
        why[rule] += 1; out.append(dict(r, pid=None, rule=rule)); continue
    x = c[0]
    why['linked'] += 1
    out.append(dict(r, unit=unit, pid=x[0], rule='for_num_street_unique_78015_78006', bcad_addr=x[3], covered=bool(x[4] or x[5]), subd=x[6], legal=x[7]))
json.dump(out, open(sys.argv[3], 'w'))
print(dict(why))
L = [o for o in out if o.get('pid')]
print('linked permits', len(L), 'props', len({o['pid'] for o in L}), 'first-permit props', len({o['pid'] for o in L if not o['covered']}))
