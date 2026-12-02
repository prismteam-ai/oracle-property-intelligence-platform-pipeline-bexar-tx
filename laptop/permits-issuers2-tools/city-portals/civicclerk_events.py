# List all CivicClerk events (OData paging, 2 s gap). usage: civicclerk_events.py <tenant> <out.json>
import json,sys,time,urllib.request
t,out=sys.argv[1],sys.argv[2]
url=f"https://{t}.api.civicclerk.com/v1/Events?$orderby=startDateTime%20asc"
allv=[]
while url:
    r=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 Chrome/130'}),timeout=60)
    if r.status!=200: raise SystemExit(r.status)
    d=json.load(r); allv+=d['value']; url=d.get('@odata.nextLink'); time.sleep(2)
json.dump(allv,open(out,'w'))
print(len(allv))
