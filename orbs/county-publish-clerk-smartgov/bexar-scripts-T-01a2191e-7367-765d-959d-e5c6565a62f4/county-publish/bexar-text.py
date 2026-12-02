import csv, io, sys
p = 'county-coverage/parcel-counts.csv'
lines = open(p, encoding='utf-8').read().split('\n')
i = next(k for k, l in enumerate(lines) if l.startswith('TX,bexar,'))
row = next(csv.reader([lines[i]]))
old = row[3]
keep = old[:old.index(' Counted key:')]
assert keep.endswith('= 752,257 real and mobile-home accounts.')
new = keep + (" The published County group (Atlas #197) holds 751,360: the BCAD account list plus 2,742 accounts found by ID probe."
  " It leaves out about 5,236 accounts BCAD withholds publicly (HTTP 204 for 2026; live parcels with 2026 Tax Office rows,"
  " likely Tax Code 25.025 confidential owners, not retired) and includes about 4,300 outside the 2026-07-18 certified count"
  " (about 1,988 UDI parent records, 173 created after certification, about 2,200 unidentified; the same surplus shows in Personal and Mineral)."
  " 1237742 and 633905 are not in the group."
  " Replaces the earlier upper bound 739,972, a state-category sum without M1 mobile homes (17,473)")
suffix = ' (meet-backfill-progress-report county-coverage/parcel-counts.csv as pinned 2026-11-27)'
print('text', len(new), 'with persist suffix', len(new + suffix))
assert len(new + suffix) <= 1024
row[3] = new
b = io.StringIO(); csv.writer(b, lineterminator='').writerow(row); lines[i] = b.getvalue()
open(p, 'w', encoding='utf-8').write('\n'.join(lines))
