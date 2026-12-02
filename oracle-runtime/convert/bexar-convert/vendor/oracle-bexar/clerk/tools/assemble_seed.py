"""Add the Seed group to a handler output ZIP (CLI 2 seed mode writes county_name=Bexar, which the
live lexicon rejects). Seed CID resolved from the live manifest at run time.
usage: assemble_seed.py <prepared.zip> <transformed.zip> <out_dir>"""
import json,sys,zipfile,os,urllib.request
prep,tz,out=sys.argv[1:4]
m=json.load(urllib.request.urlopen('https://lexicon.elephant.xyz/api/manifest',timeout=30))
seed_cid=m['Seed']['ipfsCid']
p=zipfile.ZipFile(prep); parcel=json.loads(p.read('parcel.json')); address=json.loads(p.read('address.json'))
d=out; os.makedirs(d,exist_ok=True)
for n in zipfile.ZipFile(tz).namelist():
    if n.startswith('data/') and n.endswith('.json'): open(os.path.join(d,os.path.basename(n)),'wb').write(zipfile.ZipFile(tz).read(n))
w=lambda n,o: open(os.path.join(d,n),'w').write(json.dumps(o,indent=2))
w('parcel.json',{'parcel_identifier':parcel['parcel_identifier'],'source_http_request':parcel['source_http_request'],'request_identifier':parcel['request_identifier']})
w('address.json',{'unnormalized_address':address['unnormalized_address'],'source_http_request':address['source_http_request'],'request_identifier':address['request_identifier']})
w('address_has_parcel.json',{'from':{'/':'./address.json'},'to':{'/':'./parcel.json'}})
w(f'{seed_cid}.json',{'label':'Seed','relationships':{'address_has_parcel':{'/':'./address_has_parcel.json'}}})
