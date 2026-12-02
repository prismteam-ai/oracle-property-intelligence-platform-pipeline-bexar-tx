import sys, zipfile, re, os, json
from multiprocessing import Pool
rx = re.compile(rb'"LegalDescription"\s*:\s*("(?:[^"\\]|\\.)*"|null)')
def one(path):
    pid = os.path.basename(path)[:-4]
    try:
        with zipfile.ZipFile(path) as z:
            b = z.read(pid + '.json')
        m = rx.search(b)
        return pid, (json.loads(m.group(1)) if m else None)
    except Exception as e:
        return pid, '__ERR__'
def paths():
    for root in sys.argv[2:]:
        for dp, _, fs in os.walk(root):
            for f in fs:
                if f.endswith('.zip'): yield os.path.join(dp, f)
seen = set()
with Pool(2) as p, open(sys.argv[1], 'w') as out:
    for pid, leg in p.imap_unordered(one, paths(), chunksize=256):
        if pid in seen: continue
        seen.add(pid); out.write(json.dumps([pid, leg]) + '\n')
