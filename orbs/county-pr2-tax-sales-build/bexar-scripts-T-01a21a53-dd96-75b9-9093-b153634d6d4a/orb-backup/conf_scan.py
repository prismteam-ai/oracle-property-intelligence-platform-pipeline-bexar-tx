"""Stream BCAD capture tars from the IPFS gateway (by Filebase CID) and record each account's owner
confidentiality flags. Writes ~/levers/review/owner-flags.jsonl (pid, flags only; no names)."""
import io, json, os, subprocess, sys, tarfile, zipfile
from concurrent.futures import ThreadPoolExecutor
S3 = '/home/user/workspace/.amp/in/orb-backup/s3.sh'; B = os.environ['FILEBASE_BUCKET']
OUT = '/home/user/levers/review'; os.makedirs(OUT, exist_ok=True)

def keys(pre):
    out = subprocess.run([S3, 's3', 'ls', f's3://{B}/{pre}'], capture_output=True, text=True).stdout.split('\n')
    return sorted(pre + l.split()[-1] for l in out if l.strip() and not l.strip().endswith('MANIFEST.txt') and not l.strip().startswith('PRE'))

def cid(k):
    return json.loads(subprocess.run([S3, 's3api', 'head-object', '--bucket', B, '--key', k, '--query', 'Metadata'], capture_output=True, text=True).stdout)['Cid']

def scan(group):
    urls = ' '.join(f"'https://ipfs.filebase.io/ipfs/{cid(k)}'" for k in group)
    p = subprocess.Popen(['bash', '-c', f'for u in {urls}; do curl -sS -f --retry 5 -m 1800 "$u"; done'], stdout=subprocess.PIPE)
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

groups = [keys('transfer/county2/bcad-laptop/')] + [[k] for k in keys('transfer/county2/bcad-orb/')]
n = 0
with open(f'{OUT}/owner-flags.jsonl', 'w') as f, ThreadPoolExecutor(8) as ex:
    for g, rows in ex.map(scan, groups):
        for r in rows: f.write(json.dumps(r) + '\n')
        n += len(rows); print(g, len(rows), n, flush=True)
print('DONE', n, flush=True)
