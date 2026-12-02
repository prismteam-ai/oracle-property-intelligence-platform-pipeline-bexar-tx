import re, sys, glob, json, os, collections
D = sys.argv[1]; out = sys.argv[2]
rx = re.compile(r'^(?P<type>.*?)\s(?P<num>20\d\d-\d{4,5})\s+(?P<addr>\d+[A-Za-z]?\s[^$\d]*?[A-Za-z#0-9.]+)(?:\s{2,}(?P<rest>.*))?$')
hdr = re.compile(r'From:\s*(\d+/\d+/\d{4})\s+To:\s*(\d+/\d+/\d{4})')
rows = []; per = collections.Counter()
for t in sorted(glob.glob(f"{D}/*.txt")):
    L = open(t).read().splitlines(); win = -1; rng = None
    for i, l in enumerate(L):
        if 'Fees Collected By Permit Type' in l:
            win = i + 400
            m = hdr.search(L[i+1] if i+1 < len(L) else ''); rng = m.groups() if m else rng
            continue
        if i > win: continue
        m = rx.match(l)
        if not m: continue
        dates = re.findall(r'\d{1,2}/\d{1,2}/\d{4}', m['rest'] or '')
        rows.append(dict(packet=os.path.basename(t)[:-4], line=i+1, report_from=rng[0] if rng else None, report_to=rng[1] if rng else None,
                         permit_number=m['num'], address=re.sub(r'\s+', ' ', m['addr']).strip(), permit_type_fragment=m['type'].strip() or None, dates=dates))
        per[(os.path.basename(t)[:-4], rng)] += 1
with open(out, 'w') as f:
    for r in rows: f.write(json.dumps(r) + "\n")
for k, v in sorted(per.items()): print(k, v)
u = {r['permit_number']: r['address'] for r in rows}
print("fee rows", len(rows), "unique permits", len(u), "unique addresses", len({a.upper() for a in u.values()}))
print("permit number years", collections.Counter(n[:4] for n in u))
