#!/bin/sh
# usage: lf_search.sh '<laserfiche search syntax>' [end]
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
cd ~/bexar-data/permits-issuers2-tools/paper-large/tmp
python3 -I -c 'import json,sys;print(json.dumps({"repoName":"SCHERTZ","searchSyn":sys.argv[1],"searchUuid":"","sortColumn":"","startIdx":0,"endIdx":int(sys.argv[2]),"getNewListing":True,"sortOrder":2,"displayInGridView":False}))' "$1" "${2:-50}" > q.json
curl -sS -c lf.cj -b lf.cj -A "$UA" -H 'Content-Type: application/json' -X POST 'https://laserfiche.schertzweb.com/WebLink/SearchService.aspx/GetSearchListing' -d @q.json > sr.json
python3 -I -c '
import json;d=json.load(open("sr.json"))["data"]
print("hits:",d.get("hitCount"), d.get("errMsg") if isinstance(d,dict) else "")
for e in (d.get("results") or []):
  if e: print(e.get("entryId"),"|",e.get("name"),"|",e.get("extension"),"|",e.get("path") or "")'
sleep 2
