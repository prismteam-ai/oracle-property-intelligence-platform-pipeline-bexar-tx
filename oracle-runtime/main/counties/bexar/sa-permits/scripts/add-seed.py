"""Write the property's exact published Seed group (parcel, address, address_has_parcel, root)
into a transformed data/ directory, from the prepared ZIP's parcel.json and address.json."""
import json, sys, zipfile
zp, data, seed_cid = sys.argv[1:4]
z = zipfile.ZipFile(zp)
for n in ('parcel.json', 'address.json'):
    json.dump(json.loads(z.read(n)), open(f'{data}/{n}', 'w'), indent=2, sort_keys=True)
json.dump({'from': {'/': './address.json'}, 'to': {'/': './parcel.json'}}, open(f'{data}/address_has_parcel.json', 'w'), indent=2)
json.dump({'label': 'Seed', 'relationships': {'address_has_parcel': {'/': './address_has_parcel.json'}}}, open(f'{data}/{seed_cid}.json', 'w'), indent=2)
