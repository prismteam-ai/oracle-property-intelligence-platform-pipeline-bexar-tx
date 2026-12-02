import glob, json, os, zipfile, collections
c = collections.Counter(); conf = []
for z in glob.glob('/home/user/bexar-data/bcad/captures/*/*.zip'):
    pid = os.path.basename(z)[:-4]
    zz = zipfile.ZipFile(z)
    if f'{pid}.json' not in zz.namelist(): c['no_json'] += 1; continue
    d = json.loads(zz.read(f'{pid}.json'))
    det = (d.get('detail_2026') or {}).get('response') or {}
    o = det.get('Owner') or {}
    c[f"conf={o.get('ConfidentialFlag')} web={o.get('WebSuppression')} name={'y' if o.get('FullName') else 'n'} addr={'y' if (o.get('AddressLine2') or o.get('AddressLine1')) else 'n'}"] += 1
    if o.get('ConfidentialFlag') == 'T' or o.get('WebSuppression') not in (None, 'N'): conf.append(pid)
print(c.most_common()); json.dump(conf, open('/home/user/levers/nosales/confidential-probe.json', 'w')); print(len(conf))
