import csv,glob,io,zipfile,sys,re,os
d=sys.argv[1]; out=os.path.join(d,'mh-install-bexar.csv')
DROP={'CONSUMER_NAME','CONSUMER_HOME_PHONE_NBR','CONSUMER_WORK_PHONE_NBR','CONSUMER_ADDR_LINE1','CONSUMER_ADDR_LINE2','CONSUMER_ADDR_LINE3'}
w=None;n=0;seen=set()
for z in sorted(glob.glob(os.path.join(d,'mh-install-*.zip'))):
    zf=zipfile.ZipFile(z)
    for nm in zf.namelist():
        for r in csv.DictReader(io.TextIOWrapper(zf.open(nm),encoding='latin-1')):
            k=(r['HOME_LABEL_NBR'],r['INSTALL_DATE'],r['SITE_ADDR_LINE1'])
            if k in seen: continue
            seen.add(k)
            o={k2:v for k2,v in r.items() if k2 not in DROP}
            m=re.search(r'(\d{5})\s*$',r['SITE_ADDR_LINE3'] or ''); o['site_zip']=m.group(1) if m else ''
            o['site_city']=(r['SITE_ADDR_LINE3'] or '').split(',')[0].strip()
            o['source_zip']=os.path.basename(z)
            if w is None: w=csv.DictWriter(open(out,'w',newline=''),fieldnames=list(o.keys())); w.writeheader()
            w.writerow(o); n+=1
print(n,out)
