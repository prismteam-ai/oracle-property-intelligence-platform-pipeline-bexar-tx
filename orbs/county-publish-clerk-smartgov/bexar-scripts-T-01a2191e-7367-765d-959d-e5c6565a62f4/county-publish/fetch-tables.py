# Download every part of the published Bexar County tables by CID from the Filebase public gateway
# (raw UnixFS file via the path gateway) into ~/bexar-data/published/tables/<table>/<cid>.parquet.
import json, os, subprocess, sys
root = json.load(open(os.path.expanduser('~/bexar-data/published/tables-root.json')))
base = os.path.expanduser('~/bexar-data/published/tables')
for name, t in sorted(root['tables'].items()):
    for p in t['parts']:
        cid = p['cid']['/']; d = os.path.join(base, name); os.makedirs(d, exist_ok=True)
        f = os.path.join(d, f'{cid}.parquet')
        if os.path.exists(f) and os.path.getsize(f) == p['bytes']: continue
        subprocess.run(['curl', '-sS', '--fail', '--retry', '5', '--max-time', '1800', '-o', f + '.tmp', f'https://ipfs.filebase.io/ipfs/{cid}'], check=True)
        n = os.path.getsize(f + '.tmp')
        if n != p['bytes']: sys.exit(f'{name} {cid}: {n} bytes, expected {p["bytes"]}')
        os.rename(f + '.tmp', f); print(name, cid, n, flush=True)
print('all parts', flush=True)
