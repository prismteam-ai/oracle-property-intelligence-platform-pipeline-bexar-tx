#!/bin/sh
# usage: lf_ctx.sh <entryId> '<search syntax>' [count]
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
cd ~/bexar-data/permits-issuers2-tools/paper-large/tmp
python3 -I -c 'import json,sys;print(json.dumps({"repoName":"SCHERTZ","entryId":int(sys.argv[1]),"count":int(sys.argv[3]),"start":0,"search":sys.argv[2]}))' "$1" "$2" "${3:-10}" > qc.json
curl -sS -c lf.cj -b lf.cj -A "$UA" -H 'Content-Type: application/json' -X POST 'https://laserfiche.schertzweb.com/WebLink/DocumentService.aspx/GetContextHitListing' -d @qc.json > ctx.json
python3 -I -c '
import json,re;d=json.load(open("ctx.json"))["data"]
hs=d.get("hits") or d.get("results") or d
if isinstance(hs,dict): print(list(hs.keys())[:20])
for h in (hs if isinstance(hs,list) else []):
  print("p",h.get("pageNum"),":",re.sub(r"<[^>]+>","",str(h.get("context") or h.get("hitContext") or h))[:300])'
sleep 2
