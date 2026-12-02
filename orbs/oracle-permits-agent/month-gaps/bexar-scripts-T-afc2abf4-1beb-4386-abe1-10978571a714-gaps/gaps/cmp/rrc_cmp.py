"""Compare our published RRC months with source months for spudded Bexar permits (issue date)."""
import gzip, csv, sys, collections
ours = list(csv.DictReader(open(sys.argv[2])))
om = {r['permit_issue_date'][:7] for r in ours if r['permit_issue_date']}
on = {r['permit_number'].lstrip('0') for r in ours}
W = lambda m: '1977-06' <= m <= '2026-11'
src = {}
for line in gzip.open(sys.argv[1], 'rt', encoding='latin-1'):
    if line[11:14] != '029': continue
    pn = line[2:9].lstrip('0'); iss = line[129:137]; sp = line[153:161]
    if sp.strip('0 ') == '': continue
    m = f"{iss[:4]}-{iss[4:6]}"
    if W(m) and (pn not in src or m < src[pn]): src[pn] = m
sm = set(src.values())
print('ours months', len({m for m in om if W(m)}), 'source spudded permits', len(src), 'months', len(sm))
missing = {pn: m for pn, m in src.items() if pn not in on}
mm = collections.Counter(m for m in missing.values() if m not in om)
print('source spudded permits not in ours', len(missing), '; in months we lack:', sum(mm.values()), 'months', len(mm))
print('our months not in source spudded', len({m for m in om if W(m)} - sm))
print(sorted(mm.items())[:40])
