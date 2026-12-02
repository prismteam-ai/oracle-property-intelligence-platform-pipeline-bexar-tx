import sys, csv, glob, re, collections, random
src = open('/Users/utkuozdil/bexar-data/permits-issuers-tools/buildsa_estimate.py').read()
exec(src.split('pub = pq.read_table')[0])
NONPERMIT = re.compile(r'Application|Complaint|Investigation|Request|Inquiry|Verification|Contact Information|Board of Adjustment|Zoning|Plat|Determination|Bond|Case|Renewal|Extension|Periodic|Tag', re.I)
um = []
for f in glob.glob(sys.argv[1] + '/Building_*.csv'):
    for r in csv.DictReader(open(f, encoding='utf-8-sig', errors='replace')):
        t = r.get('Record Type') or ''; n = r.get('Record Number') or ''
        if 'TMP' in n or NONPERMIT.search(t): continue
        k = key(r.get('Address'))
        if k and k not in idx: um.append((r['Address'], k, t))
random.seed(1); print(len(um)); [print(x) for x in random.sample(um, 20)]
