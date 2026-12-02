import sys, csv, glob, re, collections
exec(open('/Users/utkuozdil/bexar-data/permits-issuers-tools/buildsa_estimate.py').read().split('addr = pq.read_table')[0].replace("A = ", "A = "))
NONPERMIT = re.compile(r'Application|Complaint|Investigation|Request|Inquiry|Verification|Contact Information|Board of Adjustment|Zoning|Plat|Determination|Bond|Case|Renewal|Extension|Periodic|Tag', re.I)
c = collections.Counter(); ex = collections.defaultdict(list)
for f in glob.glob(sys.argv[1] + '/*.csv'):
    mod = f.split('/')[-1].split('_')[0]
    for r in csv.DictReader(open(f, encoding='utf-8-sig', errors='replace')):
        t = r.get('Record Type') or ''; n = r.get('Record Number') or ''
        if 'TMP' in n or NONPERMIT.search(t): continue
        a = (r.get('Address') or '').strip()
        reason = 'blank' if not a else ('nokey' if not key(a) else 'key')
        c[(mod, reason)] += 1
        if reason == 'nokey' and len(ex[mod]) < 6: ex[mod].append(a)
print(c); print(dict(ex))
