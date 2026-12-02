"""Stream our own BCAD capture tars from Filebase (transfer/county2/bcad-*) and pull raw
fields for the #197 no-sales accounts. Nothing is written except one summary row per account."""
import io, json, os, subprocess, sys, tarfile, zipfile
from concurrent.futures import ThreadPoolExecutor
import duckdb

S3 = '/home/user/workspace/.amp/in/orb-backup/s3.sh'
B = os.environ['FILEBASE_BUCKET']
OUT = '/home/user/levers/nosales/raw-fields.jsonl'
want = set(r[0] for r in duckdb.sql("select pid from '/home/user/levers/nosales/nosales.parquet'").fetchall())


def fields(pid, data):
    z = zipfile.ZipFile(io.BytesIO(data))
    name = f'{pid}.json'
    if name not in z.namelist():
        return {'pid': pid, 'files': z.namelist()}
    d = json.loads(z.read(name))
    det = (d.get('detail_2026') or {}).get('response') or {}
    deeds = (d.get('deeds') or {}).get('response') or []
    sc = sorted({(x.get('StateCode') or '').strip() for x in (det.get('Land') or []) + (det.get('Improvements') or []) if x.get('StateCode')})
    ex = det.get('Exemptions') or []
    return {
        'pid': pid, 'type': (det.get('PropertyTypeCode') or {}).get('Code'), 'group': det.get('GroupCodes'),
        'state_codes': sc, 'exemptions': [json.dumps(e)[:300] for e in ex],
        'owner': json.dumps(det.get('Owner'))[:400], 'deeds': len(deeds), 'deed_sample': json.dumps(deeds[:2])[:600],
        'has_detail': bool(det), 'keys': list(d)}


def one(key):
    # a list of keys is one tar split into byte parts: stream them back to back
    parts = key if isinstance(key, list) else [key]
    cmd = ' ; '.join(f"'{S3}' s3 cp 's3://{B}/{k}' -" for k in parts)
    p = subprocess.Popen(['bash', '-c', cmd], stdout=subprocess.PIPE)
    key = parts[0]
    rows = []
    with tarfile.open(fileobj=p.stdout, mode='r|') as t:
        for m in t:
            n = m.name
            if not n.endswith('.zip') or '/captures/' not in n:
                continue
            pid = os.path.basename(n)[:-4]
            if pid in want:
                rows.append(fields(pid, t.extractfile(m).read()))
    p.wait()
    return key, rows


def ls(pre):
    out = subprocess.run([S3, 's3', 'ls', f's3://{B}/{pre}'], capture_output=True, text=True).stdout.split('\n')
    return sorted(pre + l.split()[-1] for l in out if l.strip() and not l.strip().endswith('MANIFEST.txt') and not l.strip().startswith('PRE'))


keys = [ls('transfer/county2/bcad-laptop/')] + ls('transfer/county2/bcad-orb/')
print(len(keys), 'objects', len(want), 'wanted', flush=True)
seen = 0
with open(OUT, 'w') as f, ThreadPoolExecutor(8) as ex:
    for key, rows in ex.map(one, keys):
        for r in rows:
            f.write(json.dumps(r) + '\n')
        seen += len(rows)
        print(key, len(rows), seen, flush=True)
