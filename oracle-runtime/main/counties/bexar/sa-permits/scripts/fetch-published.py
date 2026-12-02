"""Fetch the exact published Seed entities and County `property` record of BCAD accounts.
Input TSV: <bcad_prop_id> <county property record cid> <property_cid (= Seed root cid)>
(from the Atlas TX/bexar/county `property` table). Blocks come from a public IPFS gateway as
raw dag-json; the CLI's `hash` later proves them by reproducing the published property CID.
Usage: python3 -I fetch-published.py <tsv> <out_dir> [gateway]"""
import json, os, subprocess, sys, time
tsv, out = sys.argv[1], sys.argv[2]
gw = sys.argv[3] if len(sys.argv) > 3 else 'https://gateway.pinata.cloud'
os.makedirs(out, exist_ok=True)
def block(cid):
    p = os.path.join(out, 'blocks', cid + '.json')
    if os.path.exists(p): return json.load(open(p))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    for a in range(4):
        try:
            b = subprocess.run(['curl', '-fsS', '-m', '60', '-H', 'Accept: application/vnd.ipld.raw', f'{gw}/ipfs/{cid}?format=raw'], capture_output=True, check=True).stdout
            d = json.loads(b)
            open(p, 'wb').write(b); return d
        except Exception as e:
            time.sleep(2 * (a + 1)); err = e
    raise SystemExit(f'fetch failed {cid}: {err}')
def unlink(d):  # dag-json link {"/": cid} -> cid
    return d['/'] if isinstance(d, dict) and set(d) == {'/'} else None
res = {}
for line in open(tsv):
    pid, prop_cid, root_cid = line.split()
    root = block(root_cid); assert root['label'] == 'Seed', root
    rel = block(unlink(root['relationships']['address_has_parcel']))
    address = block(unlink(rel['from'])); parcel = block(unlink(rel['to']))
    assert parcel['parcel_identifier'] == pid, (pid, parcel)
    prop = block(prop_cid); assert prop['parcel_identifier'] == pid, (pid, prop)
    res[pid] = {'property_cid': root_cid, 'property_record_cid': prop_cid, 'address': address, 'parcel': parcel, 'property': prop}
json.dump(res, open(os.path.join(out, 'published.json'), 'w'), indent=1, sort_keys=True)
print(len(res), 'properties')
