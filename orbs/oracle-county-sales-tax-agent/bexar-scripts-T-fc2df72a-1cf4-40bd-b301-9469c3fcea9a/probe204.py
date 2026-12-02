# For 204 IDs: taxing-jurisdiction 2026 + 2027 rows (values only). 1 worker, ~1 req/s. usage: probe204.py ids.txt outdir
import sys,os,time,json,urllib.request,urllib.error
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
B="https://hgo.harrisgovern.com/bexar/api/property/property-details/"
ids=[l.strip() for l in open(sys.argv[1]) if l.strip()]; out=sys.argv[2]; os.makedirs(out,exist_ok=True); delay=1.0
def get(u):
    global delay
    for a in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=30) as r: return r.status,r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429,403,503): delay=min(delay*2,60); time.sleep(delay*5); continue
            return e.code,b""
        except Exception: time.sleep(5)
    return -1,b""
for p in ids:
    f=f"{out}/{p}.json"
    if os.path.exists(f): continue
    rec={"pid":p}
    for y in (2026,2027):
        s,b=get(B+f"property-taxing-jurisdiction-and-rate?PropertyId={p}&Year={y}"); time.sleep(delay)
        rec[f"tj{y}_status"]=s
        try: rec[f"tj{y}"]=json.loads(b) if b else None
        except Exception: rec[f"tj{y}"]=None
    json.dump(rec,open(f,"w"))
