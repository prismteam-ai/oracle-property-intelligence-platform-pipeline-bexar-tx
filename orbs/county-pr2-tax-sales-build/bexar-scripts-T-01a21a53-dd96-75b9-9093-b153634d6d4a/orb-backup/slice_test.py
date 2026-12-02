import json, math, os, subprocess, hashlib, sys
H=os.path.expanduser("~"); HERE="/home/user/workspace/.amp/in/orb-backup"; wd=sys.argv[1]; PART=int(sys.argv[2])
env={**os.environ,"ELEPHANT_SCHEMA_CACHE_DIR":f"{H}/bexar-data/converted/_work/schema-cache-pinned","ELEPHANT_OFFLINE":"1"}
P=f"{H}/bexar-data/converted/bcad/props"; n=[]
for s in sorted(os.listdir(P))[100:140]: n+=[(f,f"{P}/{s}/{f}") for f in os.listdir(f"{P}/{s}")]
n=sorted(n)[:11000]
def hsh(d,t):
    p=subprocess.run([f"{H}/bexar-data/bin/elephant-cli","--json","hash",d,"-o",f"{wd}/z{t}","-c",f"{wd}/{t}.csv","--output-car",f"{wd}/{t}.car"],capture_output=True,text=True,env=env)
    subprocess.run(["rm","-rf",f"{wd}/z{t}"]); return json.loads(p.stdout)["car"]["root"]
os.makedirs(f"{wd}/all")
for f,p in n: os.link(p,f"{wd}/all/{f}")
R=hsh(f"{wd}/all","all"); roots=[]
for k in range(3):
    os.makedirs(f"{wd}/i{k}")
    for f,p in n[k*5000:(k+1)*5000]: os.link(p,f"{wd}/i{k}/{f}")
    roots.append(hsh(f"{wd}/i{k}",f"c{k}"))
def slices(total):
    m=max(1,math.ceil(total/PART)); return [(total*j//m,total*(j+1)//m) for j in range(m)]
out={}
for k in range(3):
    bd=json.loads(subprocess.run(["node",f"{HERE}/car-parts.mjs","body",f"{wd}/c{k}.car",roots[k]],capture_output=True,text=True,cwd=HERE,check=True).stdout)
    raw=open(f"{wd}/c{k}.car","rb").read()
    if k==0:
        hl=bd["start"]; sl=slices(hl+bd["end"]-bd["start"]); p1=raw[bd["start"]:bd["start"]+sl[0][1]-hl]
        rest=[(bd["start"]+a-hl,bd["start"]+b-hl) for a,b in sl[1:]]
    else: rest=[(bd["start"]+a,bd["start"]+b) for a,b in slices(bd["end"]-bd["start"])]
    out[k]=[raw[a:b] for a,b in rest]
a=["node",f"{HERE}/car-parts.mjs","index","5000",f"{wd}/h.bin",f"{wd}/x.bin"]
for k in range(3): a+=[f"{wd}/c{k}.csv",roots[k]]
idx=json.loads(subprocess.run(a,capture_output=True,text=True,cwd=HERE,check=True).stdout)
obj=open(f"{wd}/h.bin","rb").read()+p1+b"".join(b"".join(out[k]) for k in range(3))+open(f"{wd}/x.bin","rb").read()
single=open(f"{wd}/all.car","rb").read()
print(json.dumps({"root_eq":idx["root"]==R,"identical":hashlib.sha256(obj).digest()==hashlib.sha256(single).digest(),"bytes":len(obj),
 "parts":1+sum(len(v) for v in out.values())+1,"min_part":min([len(p1)+hl]+[len(x) for v in out.values() for x in v])}))
