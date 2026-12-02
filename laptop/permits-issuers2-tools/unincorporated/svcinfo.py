import sys,json,urllib.request,urllib.parse,time,subprocess
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
def get(u): return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=60))
for svc in sys.argv[1:]:
    try:
        d=get(svc+'?f=json'); time.sleep(2)
        for l in (d.get('layers') or [])+(d.get('tables') or []):
            print(subprocess.run([sys.executable,'-I',__file__.replace('svcinfo','layerinfo'),f"{svc}/{l['id']}"],capture_output=True,text=True).stdout.strip())
    except Exception as e: print(svc,'ERR',e)
