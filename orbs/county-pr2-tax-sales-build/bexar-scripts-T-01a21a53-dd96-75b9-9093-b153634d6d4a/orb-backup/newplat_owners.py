"""For the IDs in bexar-gap__newplat_targets.txt, read detail_2026 Owner from the BCAD capture zips (the sha-checked
transfer tars in ~/levers/review/tars, plus loose zips) and write {pid, owner_full_name, confidential_flag}.
owner_full_name is null when ConfidentialFlag is 'T'. Nothing else is written."""
import glob, io, json, os, subprocess, sys, tarfile, zipfile
from concurrent.futures import ThreadPoolExecutor

want = {l.strip() for l in open(sys.argv[2] if len(sys.argv) > 2 else '/home/user/workspace/.amp/in/orb-backup/bexar-gap__newplat_targets.txt') if l.strip()}
out_path = sys.argv[1]
T = '/home/user/levers/review/tars/'
L = [l.split()[0] for l in open(T + 'cids.txt')]
groups = [[k for k in L if k.startswith('bcad-laptop/')]] + [[k] for k in L if k.startswith('bcad-orb/')]


def row(pid, data):
    d = json.loads(zipfile.ZipFile(io.BytesIO(data)).read(f'{pid}.json'))
    o = ((d.get('detail_2026') or {}).get('response') or {}).get('Owner') or {}
    flag = o.get('ConfidentialFlag')
    return {'pid': pid, 'owner_full_name': None if flag == 'T' else o.get('FullName'), 'confidential_flag': flag}


def scan(g):
    rows = {}
    p = subprocess.Popen(['cat'] + [T + k.replace('/', '__') for k in g], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=p.stdout, mode='r|') as t:
        for m in t:
            pid = os.path.basename(m.name)[:-4]
            if m.name.endswith('.zip') and '/captures/' in m.name and pid in want:
                rows[pid] = row(pid, t.extractfile(m).read())
    p.wait()
    return rows


found = {}
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(scan, groups):
        found.update(r)
for z in glob.glob('/home/user/incoming/bcad-missing/x/captures/*/*.zip') + glob.glob('/home/user/bexar-data/bcad/captures/*/*.zip'):
    pid = os.path.basename(z)[:-4]
    if pid in want and pid not in found:
        found[pid] = row(pid, open(z, 'rb').read())
with open(out_path, 'w') as f:
    for pid in sorted(found, key=int):
        f.write(json.dumps(found[pid]) + '\n')
missing = sorted(want - set(found), key=int)
print(json.dumps({'targets': len(want), 'rows': len(found), 'missing': len(missing), 'missing_sample': missing[:20],
                  'confidential_T': sum(r['confidential_flag'] == 'T' for r in found.values()),
                  'name_null': sum(r['owner_full_name'] is None for r in found.values())}))
