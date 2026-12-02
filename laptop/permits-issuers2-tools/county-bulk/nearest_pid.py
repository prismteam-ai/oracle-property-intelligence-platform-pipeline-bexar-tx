"""usage: nearest_pid.py in.csv out.csv LATCOL LONCOL [max_m=150] -> adds near_pid, near_m, near_addr from MAT_NoCOSA address points (no network)."""
import sys,csv,json,glob,math,collections
inp,out,la,lo=sys.argv[1:5]; mx=float(sys.argv[5]) if len(sys.argv)>5 else 150
G=collections.defaultdict(list)
for f in glob.glob('/Users/utkuozdil/bexar-data/permits-issuers2/unincorporated-bexar/bexar-mat-nocosa/*.json'):
    if f.endswith('receipt.json'): continue
    for ft in json.load(open(f)).get('features',[]):
        a=ft['attributes']
        try: y=float(a['Latitude']); x=float(a['Longitude'])
        except: continue
        if a.get('PropID'): G[(int(y*200),int(x*200))].append((y,x,a['PropID'],a['Address']))
rows=list(csv.DictReader(open(inp,newline='')))
w=csv.DictWriter(open(out,'w',newline=''),fieldnames=list(rows[0].keys())+['near_pid','near_m','near_addr']);w.writeheader();hit=0
for r in rows:
    r.update(near_pid='',near_m='',near_addr='')
    try: y=float(r[la]); x=float(r[lo])
    except: w.writerow(r); continue
    if x>0: x=-x
    best=None;gy,gx=int(y*200),int(x*200)
    for dy in (-1,0,1):
        for dx in (-1,0,1):
            for (py,px,pid,ad) in G.get((gy+dy,gx+dx),()):
                d=math.hypot((py-y)*111000,(px-x)*111000*math.cos(math.radians(y)))
                if best is None or d<best[0]: best=(d,pid,ad)
    if best and best[0]<=mx: r.update(near_pid=best[1],near_m=round(best[0]),near_addr=best[2]);hit+=1
    w.writerow(r)
print('rows',len(rows),'attributed',hit)
