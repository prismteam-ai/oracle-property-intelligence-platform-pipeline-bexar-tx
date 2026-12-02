# polite BCAD fetcher: 1 worker, ~1 req/s, back off on 429/403. usage: bcad_fetch.py pids.txt outdir
import sys,os,time,json,urllib.request,urllib.error
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
B="https://hgo.harrisgovern.com/bexar/api/property/property-details/"
pids=[l.strip() for l in open(sys.argv[1]) if l.strip()]; out=sys.argv[2]; os.makedirs(out,exist_ok=True)
delay=1.0
def get(url):
    global delay
    for a in range(5):
        req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json","Accept-Language":"en-US,en;q=0.9"})
        try:
            with urllib.request.urlopen(req,timeout=30) as r: return r.status,r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429,403,503): delay=min(delay*2,60); print("backoff",e.code,delay,flush=True); time.sleep(delay*5); continue
            return e.code,b""
        except Exception as e: time.sleep(5)
    return -1,b""
for p in pids:
    f=f"{out}/{p}.json"
    if os.path.exists(f): continue
    s1,b1=get(B+f"property-detail-data?PropertyId={p}&Year=2026"); time.sleep(delay)
    s2,b2=get(B+f"property-deed-history?propertyId={p}"); time.sleep(delay)
    rec={"pid":p,"detail_status":s1,"deed_status":s2}
    try: rec["detail"]=json.loads(b1) if b1 else None
    except Exception: rec["detail_raw"]=b1[:500].decode('latin1')
    try: rec["deeds"]=json.loads(b2) if b2 else None
    except Exception: rec["deeds_raw"]=b2[:500].decode('latin1')
    json.dump(rec,open(f,"w"))
print("done",len(pids))
