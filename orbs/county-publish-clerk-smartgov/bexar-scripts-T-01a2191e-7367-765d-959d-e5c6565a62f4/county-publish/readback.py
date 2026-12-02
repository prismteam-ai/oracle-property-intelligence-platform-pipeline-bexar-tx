# Read back root, first/last shard, first/last property (Seed + County blocks) of a County archive by CID, hashed.
import base64, hashlib, json, subprocess, sys
GW = 'https://ipfs.filebase.io'
def get(c):
    b = subprocess.run(['curl', '-fsS', '-m', '120', f'{GW}/ipfs/{c}?format=raw'], capture_output=True, check=True).stdout
    h = 'b' + base64.b32encode(bytes([1, 0xa9, 2, 0x12, 0x20]) + hashlib.sha256(b).digest()).decode().lower().rstrip('=')
    assert h == c, f'{c}: bytes do not hash to the CID'
    return json.loads(b), len(b)
root = sys.argv[1]; out = []
r, n = get(root); out.append(('root', root, n, r['label'], r['properties'], len(r['shards'])))
for name, s in (('first shard', r['shards'][0]['/']), ('last shard', r['shards'][-1]['/'])):
    d, n = get(s); out.append((name, s, n, len(d['properties'])))
    p = d['properties'][0 if name == 'first shard' else -1]
    for k, v in p['data_groups'].items():
        g, n = get(v['/']); out.append((('first' if name == 'first shard' else 'last') + ' property ' + g['label'], v['/'], n))
for o in out: print(*o, 'OK')
