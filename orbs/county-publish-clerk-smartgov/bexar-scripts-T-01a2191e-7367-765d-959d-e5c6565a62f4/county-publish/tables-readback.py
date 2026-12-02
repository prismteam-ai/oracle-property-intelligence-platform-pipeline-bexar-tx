# Read back a CountyTables root and the root block of every part by CID through ipfs.filebase.io, hashed.
# Parts are UnixFS (dag-pb or raw); ?format=raw returns the block; hash it with the codec of the part CID.
import base64, hashlib, json, subprocess, sys
GW = 'https://ipfs.filebase.io'
def b32(prefix, b): return 'b' + base64.b32encode(prefix + hashlib.sha256(b).digest()).decode().lower().rstrip('=')
def get(c):
    return subprocess.run(['curl', '-fsS', '--retry', '3', '-m', '120', f'{GW}/ipfs/{c}?format=raw'], capture_output=True, check=True).stdout
root = sys.argv[1]
b = get(root); assert b32(bytes([1, 0xa9, 2, 0x12, 0x20]), b) == root, 'root does not hash'
d = json.loads(b); assert d['label'] == 'CountyTables'
print('tables root', root, len(b), 'county_root', d['county_root']['/'], len(d['tables']), 'tables OK')
n = 0
for t, v in sorted(d['tables'].items()):
    for p in v['parts']:
        c = p['cid']['/']; pb = get(c)
        prefix = bytes([1, 0x70, 0x12, 0x20]) if c.startswith('bafy') else bytes([1, 0x55, 0x12, 0x20])
        assert b32(prefix, pb) == c, f'{t} {c} does not hash'
        n += 1
print(n, 'parts read back by CID, all hash OK')
