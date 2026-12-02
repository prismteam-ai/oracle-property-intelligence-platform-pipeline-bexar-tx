#!/usr/bin/env python3
"""arc2csv.py out.csv page1.json page2.json ... : flatten ArcGIS query pages to CSV with source url column from receipt."""
import sys, json, csv, os
out=sys.argv[1]; rows=[]; keys=[]
for p in [x for x in sys.argv[2:] if not x.endswith(".receipt.json")]:
    url=json.load(open(p+'.receipt.json'))['source_http_request']['url']
    for f in json.load(open(p)).get('features',[]):
        a=dict(f['attributes']); a['_source_url']=url; rows.append(a)
        for k in a:
            if k not in keys: keys.append(k)
w=csv.DictWriter(open(out,'w',newline=''),keys); w.writeheader(); w.writerows(rows); print(len(rows),'rows')
