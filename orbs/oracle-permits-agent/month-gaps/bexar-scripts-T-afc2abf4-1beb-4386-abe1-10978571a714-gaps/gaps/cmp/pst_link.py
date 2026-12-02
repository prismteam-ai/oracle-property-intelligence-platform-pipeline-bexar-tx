"""Link Bexar UST installs (data.texas.gov jx8f-z4hu) in months we lack to BCAD by unique number+street with zip agreement."""
import csv, sys, json, collections, duckdb
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/bexar')
from addrmatch import situs_index, match
W = lambda m: '1999-10' <= m <= '2026-11'
ours = list(csv.DictReader(open(sys.argv[2])))
def first(r):
    for k in ('permit_issue_date', 'application_received_date', 'completion_date', 'final_inspection_date', 'permit_close_date'):
        if r[k]: return r[k][:7]
om = {first(r) for r in ours} - {None}
pub = {(r['bcad_pid'], r['completion_date']) for r in ours}
con = duckdb.connect('/tmp/bexar/bx.duckdb', read_only=True)
idx = situs_index(con)
cov = {p: (a or b) for p, a, b in con.sql("select pid,in202,inp5 from props").fetchall()}
out, why = [], collections.Counter()
for r in csv.DictReader(open(sys.argv[1])):
    d = (r['ust_install_date'] or '')[:10]
    if not W(d[:7]): continue
    if d[:7] in om: why['month_already_covered'] += 1; continue
    pid, rule, c = match(idx, r['facility_address'], (r['facility_zip_code'] or '')[:5])
    if not pid: why[rule] += 1; continue
    z = [x for x in c if x[0] == pid][0][2]
    if z and r['facility_zip_code'][:5] and z != r['facility_zip_code'][:5]: why['zip_disagree'] += 1; continue
    if (pid, d) in pub: why['already_published'] += 1; continue
    out.append(dict(pid=pid, rule=rule, fac=r['pst_facility_number'], tank=r['tank_number'], install=d, status=r['ust_status'],
                    addr=r['facility_address'], city=r['facility_city'], zip=r['facility_zip_code'], name=r['regulated_entity_name'],
                    bcad=[x for x in c if x[0] == pid][0][3], first=not cov.get(pid, False)))
json.dump(out, open(sys.argv[3], 'w'), indent=1)
print(len(out), 'tanks', len({(o['fac']) for o in out}), 'facilities', len({o['install'][:7] for o in out}), 'months',
      len({o['pid'] for o in out if o['first']}), 'first-permit props', dict(why))
