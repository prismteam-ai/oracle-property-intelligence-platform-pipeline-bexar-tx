import gzip,sys,collections
def months(a,b):
    y,m=a; out=[]
    while (y,m)<=b:
        out.append(f"{y:04d}-{m:02d}"); m+=1
        if m>12: y+=1;m=1
    return out
W=set(months((1977,6),(2026,11))); N=len(W)
recs=collections.Counter(); first={}; spud=collections.Counter(); onshore=0; tot=0
for line in gzip.open(sys.argv[1],'rt',encoding='latin-1'):
    if line[11:14]!='029': continue
    tot+=1
    pn=line[2:9]; iss=line[129:137]; sp=line[153:161]
    im=f"{iss[:4]}-{iss[4:6]}"
    if im in W:
        recs[im]+=1
        if pn not in first or iss<first[pn]: first[pn]=iss
    sm=f"{sp[:4]}-{sp[4:6]}"
    if sm in W: spud[sm]+=1
fm=collections.Counter(f"{v[:4]}-{v[4:6]}" for v in first.values())
print("bexar records",tot,"in-window issued records",sum(recs.values()),"distinct permits",len(first))
for name,c in [("issued (all records incl amendments)",recs),("first issue per permit",fm),("spud date",spud)]:
    print(f"{name}: months with >=1 = {len(c)} / {N}; empty = {N-len(c)}; pct={len(c)/N:.1%}")
yr=collections.Counter(m[:4] for m in recs)
print("months-with-permits by year:",dict(sorted(yr.items())))
open('/tmp/gaps/state/rrc_monthly.tsv','w').write("\n".join(f"{m}\t{recs.get(m,0)}\t{fm.get(m,0)}\t{spud.get(m,0)}" for m in sorted(W))+"\n")
