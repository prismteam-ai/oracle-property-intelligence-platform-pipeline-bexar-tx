import csv,sys,collections
rows=list(csv.DictReader(open(sys.argv[1])))
def months(a,b):
    y,m=a; out=[]
    while (y,m)<=b:
        out.append(f"{y:04d}-{m:02d}"); m+=1
        if m>12: y+=1;m=1
    return out
W=months((1999,10),(2026,11))
tank=collections.Counter(); fac=collections.defaultdict(set); jan1=0
for r in rows:
    d=r['ust_install_date'][:7]
    if d in W:
        tank[d]+=1; fac[d].add(r['pst_facility_number'])
        if r['ust_install_date'][5:10]=='01-01': jan1+=1
print("window months",len(W),"months with tanks",len(tank),"empty",len(W)-len(tank),"tanks in window",sum(tank.values()),"facility-month events",sum(len(v) for v in fac.values()),"jan1 dates",jan1)
by_year=collections.Counter(m[:4] for m in tank)
print(dict(sorted(by_year.items())))
open('/tmp/gaps/state/pst_monthly.tsv','w').write("\n".join(f"{m}\t{tank.get(m,0)}\t{len(fac.get(m,()))}" for m in W)+"\n")
