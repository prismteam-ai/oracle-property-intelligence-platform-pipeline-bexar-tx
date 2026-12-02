import re,glob,sys
recs=set()
for f in glob.glob('/tmp/oai/*_*.xml'):
    t=open(f).read()
    for r in re.findall(r'<record>.*?</record>',t,re.S):
        if 'A1250.93S' in r or re.search(r'San Antonio (Monthly|Building Permit)',r):
            ark=re.search(r'metapth\d+',r).group(0)
            ti=re.findall(r'<dc:title>([^<]*)',r)
            d=re.findall(r'<dc:date>([^<]*)',r)
            idn=re.findall(r'txdoc: ([^<]*)',r)
            recs.add((d[0] if d else '',ark,ti[0],idn[0] if idn else ''))
for x in sorted(recs): print(*x,sep=' | ')
print(len(recs),file=sys.stderr)
