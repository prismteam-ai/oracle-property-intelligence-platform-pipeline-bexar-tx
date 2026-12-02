"""Classify builder's unmatched legacy rows: does the street exist in BCAD (same zip / any zip)?"""
import sys, pickle, csv, gzip, collections
sys.path.insert(0, '/home/user/workspace/repo/.amp/in/orb-backup/sa')
from norm import norm_street

D = pickle.load(open('/home/user/sa/atlas/index.pkl', 'rb'))
streets = D['streets']
by_name = collections.defaultdict(set)
for (st, z) in streets:
    by_name[st].add(z)
c = collections.Counter(); missing = collections.Counter()
for r in csv.DictReader(gzip.open('/home/user/sa/builder/sa-legacy-unlinked.csv.gz', 'rt')):
    if r['reason'] != 'unmatched':
        continue
    st = norm_street(r['street_name_norm']); z = r['zip'][:5]
    if (st, z) in streets:
        c['street_in_zip_number_missing'] += 1
    elif st in by_name:
        c['street_other_zip'] += 1
    else:
        c['street_absent'] += 1
        missing[st] += 1
print(c)
print(len(missing))
for k, v in missing.most_common(80):
    print(v, k)
