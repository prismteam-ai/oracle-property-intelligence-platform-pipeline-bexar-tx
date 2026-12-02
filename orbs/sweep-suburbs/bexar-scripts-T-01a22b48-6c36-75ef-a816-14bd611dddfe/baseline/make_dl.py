"""Write dl_tables.sh: curl commands for the Atlas parquet parts needed for linking.
Inputs: county.json (#215 tables root baguqeeramyirqgklin2dwmpnlezgj355gbogc4vmddhc66dpzuxlxrq7n3fa) and
permits.json (#214 tables root baguqeerapkmp45nk3sbsogczx5gddn46ecug7kjed5oqgidzatpfcoqglsyq), each fetched from
https://ipfs.filebase.io/ipfs/<root>."""
import json
c = json.load(open('county.json')); p = json.load(open('permits.json'))
for name, d, tabs in [('c', c, ['property', 'property_has_address', 'address']),
                      ('p', p, ['property', 'properties', 'property_has_property_improvement'])]:
    for t in tabs:
        for i, pt in enumerate(d['tables'][t]['parts']):
            short = 'phpi' if t == 'property_has_property_improvement' else t
            print(f"curl -s -m 900 -o {name}_{short}_{i}.parquet https://ipfs.filebase.io/ipfs/{pt['cid']['/']} &")
print("wait")
