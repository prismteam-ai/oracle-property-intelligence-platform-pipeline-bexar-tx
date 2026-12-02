"""Compare our TCEQ PST months with Bexar UST install months in data.texas.gov jx8f-z4hu."""
import csv, sys, collections
W = lambda m: '1999-10' <= m <= '2026-11'
ours = list(csv.DictReader(open(sys.argv[2])))
def first(r):
    for k in ('permit_issue_date', 'application_received_date', 'completion_date', 'final_inspection_date', 'permit_close_date'):
        if r[k]: return r[k][:7]
om = {first(r) for r in ours} - {None}; om = {m for m in om if W(m)}
inst = {m for m in (r['completion_date'][:7] for r in ours if r['completion_date']) if W(m)}
src = collections.defaultdict(set)
for r in csv.DictReader(open(sys.argv[1])):
    d = (r['ust_install_date'] or '')[:7]
    if W(d): src[d].add(r['pst_facility_number'])
sm = set(src)
print('ours months', len(om), 'ours install months', len(inst), 'source months', len(sm), 'union', len(om | sm))
miss = sorted(sm - om)
print('source months we lack', len(miss), 'facilities', sum(len(src[m]) for m in miss))
print('our months not in source', len(om - sm))
fac = {f for m in miss for f in src[m]}
print(len(fac), sorted(fac)[:10])
