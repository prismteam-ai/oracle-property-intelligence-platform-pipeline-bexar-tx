"""#196 dropped-as-retired export: every permit of the 3,086 BCAD accounts #196 dropped (--drop-published),
read from the #188 published set it merged from, with the old account's parcel and address records."""
import gzip, json, os, sys, collections
H = os.path.expanduser('~'); C3 = f'{H}/bexar-data/converted3/_work'
sys.path.insert(0, f'{H}/code/oracle-bexar-convert/bexar-convert/publish'); import merge_pi
drop = {l.strip() for l in open(f'{C3}/drop-published.txt') if l.strip()}
pub = f'{C3}/publish/published-pi188'; out = sys.argv[1]
n = collections.Counter()
with gzip.open(out, 'wt') as f:
    for line in open(f'{pub}/index.jsonl'):
        r = json.loads(line)
        if r['parcel_identifier'] not in drop: continue
        files = merge_pi.read_prop(os.path.join(pub, 'props', r['property_cid'] + '.zip'))
        n['properties'] += 1
        for p in merge_pi.permits_of(files):
            f.write(json.dumps({'permit_number': p.get('permit_number'), 'address_text': files['address.json'].get('unnormalized_address'), 'postal_code': files['address.json'].get('postal_code'), 'retired_parcel_identifier': r['parcel_identifier'], 'retired_property_cid': r['property_cid'],
                                'parcel': files['parcel.json'], 'address': files['address.json'], 'permit': p}, sort_keys=True) + '\n')
            n['permits'] += 1
print(dict(n), 'of', len(drop), 'listed')
