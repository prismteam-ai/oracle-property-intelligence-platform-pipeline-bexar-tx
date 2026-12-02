"""Stream BCAD capture tars from the IPFS gateway (by Filebase CID) and record each account's owner
confidentiality flags. Writes ~/levers/review/owner-flags.jsonl (pid, flags only; no names)."""
import io, json, os, subprocess, sys, tarfile, zipfile
from concurrent.futures import ThreadPoolExecutor
S3 = '/home/user/workspace/.amp/in/orb-backup/s3.sh'; B = os.environ.get('FILEBASE_BUCKET', '')
OUT = '/home/user/levers/review'; os.makedirs(OUT, exist_ok=True)

def keys(pre):
    out = subprocess.run([S3, 's3', 'ls', f's3://{B}/{pre}'], capture_output=True, text=True).stdout.split('\n')
    return sorted(pre + l.split()[-1] for l in out if l.strip() and not l.strip().endswith('MANIFEST.txt') and not l.strip().startswith('PRE'))

def cid(k):
    return json.loads(subprocess.run([S3, 's3api', 'head-object', '--bucket', B, '--key', k, '--query', 'Metadata'], capture_output=True, text=True).stdout)['Cid']

def scan(group):
    T = '/home/user/levers/review/tars/'
    p = subprocess.Popen(['cat'] + [T + k.split('/')[-2] + '__' + k.split('/')[-1] for k in group], stdout=subprocess.PIPE)
    rows = []
    with tarfile.open(fileobj=p.stdout, mode='r|') as t:
        for m in t:
            if not m.name.endswith('.zip') or '/captures/' not in m.name: continue
            pid = os.path.basename(m.name)[:-4]
            try:
                z = zipfile.ZipFile(io.BytesIO(t.extractfile(m).read()))
                d = json.loads(z.read(f'{pid}.json'))
            except Exception as e:
                rows.append({'pid': pid, 'err': str(e)[:80]}); continue
            o = ((d.get('detail_2026') or {}).get('response') or {}).get('Owner') or {}
            rows.append({'pid': pid, 'conf': o.get('ConfidentialFlag'), 'web': o.get('WebSuppression'),
                         'name': bool(o.get('FullName')), 'cname': bool(o.get('ConfidentialFullName')),
                         'addr': bool(o.get('AddressLine1') or o.get('AddressLine2')), 'detail': bool(o)})
    p.wait()
    return group[0], rows

L = [l.split()[0] for l in open('/home/user/levers/review/tars/cids.txt')]
groups = [['transfer/county2/' + k for k in L if k.startswith('bcad-laptop/')]] + [['transfer/county2/' + k] for k in L if k.startswith('bcad-orb/')]
# Each group's rows go to their own file once it is scanned, so a restart resumes instead of starting over.
PARTS = f'{OUT}/owner-flags.parts'; os.makedirs(PARTS, exist_ok=True)
part = lambda g: f"{PARTS}/{g[0].split('/')[-1]}.jsonl"
todo = [g for g in groups if not os.path.exists(part(g))]
print('groups', len(groups), 'todo', len(todo), flush=True)
from concurrent.futures import as_completed
with ThreadPoolExecutor(4) as ex:
    for fut in as_completed([ex.submit(scan, g) for g in todo]):
        first, rows = fut.result()
        g = next(g for g in todo if g[0] == first)
        with open(part(g) + '.tmp', 'w') as f:
            for r in rows: f.write(json.dumps(r) + '\n')
        os.replace(part(g) + '.tmp', part(g))
        print(first, len(rows), flush=True)
n = 0
with open(f'{OUT}/owner-flags.jsonl', 'w') as f:
    for g in groups:
        for l in open(part(g)): f.write(l); n += 1
print('DONE', n, flush=True)
