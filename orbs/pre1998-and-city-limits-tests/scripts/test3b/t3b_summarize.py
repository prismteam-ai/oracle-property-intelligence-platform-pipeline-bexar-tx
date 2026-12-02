# Summarize portal lookup JSONs: row count and earliest date (processed/issued/finalized/COO columns) per sampled home.
import json,re
L='/home/user/workspace/.amp/in/artifacts/t3b/lookups'
for l in open('/home/user/workspace/.amp/in/orb-backup/t3b_list2.tsv'):
    pid,sn,pd,st,yb,addr=l.rstrip('\n').split('\t')
    try: d=json.loads(json.load(open(f'{L}/p{pid}.json')))
    except Exception: print(pid,'MISSING'); continue
    rows=[r.split('\t') for r in (d['rows'] or '').split('\n') if '\t' in r]
    dates=[x for r in rows for x in r[12:16] if re.match(r'\d\d/\d\d/\d{4}',x.strip())]
    print(pid,yb,addr[:40].ljust(40),d['state'],len(rows),'earliest',min(dates,key=lambda x:x[-4:]+x[:5]) if dates else '-')
