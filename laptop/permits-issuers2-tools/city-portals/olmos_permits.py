# Extract per-permit rows from Olmos Park "Permit Report" pages in council packets (text layer only).
# usage: olmos_permits.py <packet_dir> <out.csv>
import sys,os,re,csv,glob,pymupdf
d,out=sys.argv[1],sys.argv[2]
rows=[];stats={}
dpat=re.compile(r'^\d{1,2}/\d{1,2}/\d{4}$');npat=re.compile(r'^\d{4}-\d{3,5}$')
pat=re.compile(r'^(\d{1,2}/\d{1,2}/\d{4})\s+(\d{4}-\d{3,5})\s*$')
for p in sorted(glob.glob(os.path.join(d,'*.pdf'))):
    doc=pymupdf.open(p);n=0;rp=0
    for i,pg in enumerate(doc):
        t=pg.get_text()
        if 'Permit Report' not in t: continue
        rp+=1
        L=[x.strip() for x in t.split('\n')]
        for j,l in enumerate(L):
            m=pat.match(l); k=j+1
            if not m and dpat.match(l) and j+1<len(L) and npat.match(L[j+1]):
                m=re.match(r'(.*)\s(.*)',l+' '+L[j+1]); k=j+2
            if m and k<len(L):
                rows.append({'packet':os.path.basename(p),'page':i+1,'date':m.group(1),'permit_no':m.group(2),'address':L[k],'next':' | '.join(L[k+1:k+5])});n+=1
    stats[os.path.basename(p)]=(len(doc),rp,n)
w=csv.DictWriter(open(out,'w'),fieldnames=list(rows[0].keys()));w.writeheader();w.writerows(rows)
for k,v in stats.items(): print(k,'pages',v[0],'permit_report_pages',v[1],'rows',v[2])
print('total rows',len(rows),'distinct permit_no',len({r['permit_no'] for r in rows}))
