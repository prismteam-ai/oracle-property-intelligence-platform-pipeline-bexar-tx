import sys, os, glob, collections, random
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/sa-permits/scripts"))
from xlsx_rows import rows
fs = sorted(glob.glob(os.path.expanduser("~/bexar-data/sa-permits/raw/export/*.xlsx")))
random.seed(3); c = collections.Counter(); ex = collections.defaultdict(list)
for f in random.sample(fs, 60):
    it = list(rows(f)); h = it[0]
    for v in it[1:]:
        r = dict(zip(h, v)); c['rows'] += 1
        for k in ('Parcel', 'Loc', 'Primary Applicant', 'A/P Name'):
            x = str(r.get(k) or '').strip()
            if x:
                c[k] += 1
                if len(ex[k]) < 8 and random.random() < 0.01: ex[k].append(x)
print(dict(c)); [print(k, v) for k, v in ex.items()]
