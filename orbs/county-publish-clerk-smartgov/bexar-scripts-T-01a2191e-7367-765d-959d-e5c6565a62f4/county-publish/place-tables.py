# Place the downloaded published County tables where fetch-county-tables.py puts them, checking each
# against the tables root (bytes) and its CID where it is a raw single block; UnixFS CIDs are checked later by the rebuild.
import json, os, shutil
src = os.path.expanduser('~/bexar-data/published'); D = os.path.expanduser('~/bexar-data/converted/_work/publish/published-county')
os.makedirs(D, exist_ok=True)
shutil.copy(f'{src}/tables-root.json', f'{D}/tables-root.block')
d = json.load(open(f'{D}/tables-root.block'))
for t, v in sorted(d['tables'].items()):
    p = v['parts'][0]; cid = p['cid']['/']; f = f'{src}/tables/{t}/{cid}.parquet'
    assert len(v['parts']) == 1 and os.path.getsize(f) == p['bytes'], t
    out = f'{D}/{t}.parquet'
    if not os.path.exists(out): os.link(f, out)
print(len(d['tables']), 'tables placed')
