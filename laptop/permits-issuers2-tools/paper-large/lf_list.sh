#!/bin/sh
# usage: lf_list.sh <folderId>  -> prints id|type|name
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
cd ~/bexar-data/permits-issuers2-tools/paper-large/tmp
curl -sS -c lf.cj -b lf.cj -A "$UA" -H 'Content-Type: application/json' -X POST 'https://laserfiche.schertzweb.com/WebLink/FolderListingService.aspx/GetFolderListing2' -d "{\"repoName\":\"SCHERTZ\",\"folderId\":$1,\"getNewListing\":true,\"start\":0,\"end\":500,\"sortColumn\":\"\",\"sortAscending\":true}" | python3 -I -c '
import json,sys;d=json.load(sys.stdin)["data"]
print("folder:",d.get("name"),"total:",d.get("totalEntries"))
for e in d.get("results",[]):
 if e: print(e.get("entryId"),"|",e.get("type"),"|",e.get("name"),"|",e.get("extension") or "")'
sleep 2
