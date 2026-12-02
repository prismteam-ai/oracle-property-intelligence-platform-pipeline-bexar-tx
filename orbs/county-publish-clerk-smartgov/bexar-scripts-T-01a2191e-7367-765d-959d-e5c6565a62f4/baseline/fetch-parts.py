# fetch named tables of a CountyTables root (local root json) by CID from ipfs.filebase.io; size-checked
import json, os, subprocess, sys
root, out, names = sys.argv[1], sys.argv[2], sys.argv[3:]
d = json.load(open(root)); os.makedirs(out, exist_ok=True)
for n in names:
    for i, p in enumerate(d['tables'][n]['parts']):
        f = f'{out}/{n}.{i}.parquet'
        if os.path.exists(f) and os.path.getsize(f) == p['bytes']: continue
        subprocess.run(['curl', '-fsS', '--retry', '5', '-m', '1800', '-o', f, f"https://ipfs.filebase.io/ipfs/{p['cid']['/']}"], check=True)
        assert os.path.getsize(f) == p['bytes'], f; print(n, i, p['bytes'], flush=True)
