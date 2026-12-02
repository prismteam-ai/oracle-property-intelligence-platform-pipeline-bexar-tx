# BCAD detail (owner + type only) for a list of pids; N workers (<=2), ~1 req/s each. usage: bcad_owner.py ids.txt out.jsonl workers
import sys,json,time,urllib.request,urllib.error,threading,queue,os
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
B="https://hgo.harrisgovern.com/bexar/api/property/property-details/property-detail-data?Year=2026&PropertyId="
ids=[l.strip() for l in open(sys.argv[1]) if l.strip()]; out=sys.argv[2]; W=min(2,int(sys.argv[3]))
done=set()
if os.path.exists(out): done={json.loads(l)['pid'] for l in open(out)}
q=queue.Queue(); [q.put(i) for i in ids if i not in done]; lock=threading.Lock(); f=open(out,'a')
def w():
    delay=1.0
    while True:
        try: p=q.get_nowait()
        except queue.Empty: return
        st=-1; d=None
        for a in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(B+p,headers={"User-Agent":UA}),timeout=30) as r:
                    st=r.status; b=r.read(); d=json.loads(b) if b else None; break
            except urllib.error.HTTPError as e:
                st=e.code
                if e.code in (429,403,503): delay=min(delay*2,60); time.sleep(delay*5); continue
                break
            except Exception: time.sleep(5)
        o=(d or {}).get('Owner') or {}
        rec=dict(pid=p,status=st,type=((d or {}).get('PropertyTypeCode') or {}).get('Code'),conf=o.get('ConfidentialFlag'),
                 owner=None if o.get('ConfidentialFlag')=='T' else o.get('FullName'),comment=((d or {}).get('PropertyComment') or '')[:300],
                 created=(d or {}).get('PropertyCreatedDate'))
        with lock: f.write(json.dumps(rec)+"\n"); f.flush()
        time.sleep(delay)
ts=[threading.Thread(target=w) for _ in range(W)]; [t.start() for t in ts]; [t.join() for t in ts]
