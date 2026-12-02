import re,sys,html,glob,collections,csv
rows={}
for f in glob.glob(sys.argv[1]+'/page_*.html'):
    s=open(f).read(); m=re.search(r'<tbody>(.*?)</tbody>',s,re.S)
    if not m: print('NO TBODY',f); continue
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',m.group(1),re.S):
        c=[html.unescape(re.sub('<[^>]+>','',x)).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>',tr,re.S)]
        if len(c)>=6: rows[int(c[0])]=c[:6]
w=csv.writer(open(sys.argv[1]+'/lytle_permits.csv','w')); w.writerow(['id','parcel_number','unit_id','application_number','permit_number','status'])
for k in sorted(rows): w.writerow(rows[k])
print('rows',len(rows),'id range',min(rows),max(rows))
yr=collections.Counter((r[3][:2] if re.match(r'^\d\d-',r[3]) else 'other:'+r[3][:8]) for r in rows.values())
print('app-year prefix',sorted(yr.items()))
print('status',collections.Counter(r[5] for r in rows.values()))
print('permit# blank',sum(1 for r in rows.values() if not r[4]))
pp=collections.Counter(re.sub(r'\d','9',r[1]) for r in rows.values()); print('parcel pattern',pp.most_common(10))
print('distinct parcels',len({r[1] for r in rows.values()}))
