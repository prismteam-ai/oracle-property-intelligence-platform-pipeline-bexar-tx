"""List every non-empty leaf path in the captured responses (detail/deeds), with sample counts.
Usage: leaf_paths.py <prepared-dir>"""
import json, os, sys, zipfile, collections, re
def leaves(o, p=''):
    if isinstance(o, dict):
        for k, v in o.items(): yield from leaves(v, f'{p}.{k}')
    elif isinstance(o, list):
        for v in o: yield from leaves(v, p + '[]')
    elif o is not None and not (isinstance(o, str) and not o.strip()):
        yield p, o
C = collections.Counter(); EX = {}
for f in sorted(os.listdir(sys.argv[1])):
    if not f.endswith('.zip'): continue
    rid = f[:-4]; d = json.loads(zipfile.ZipFile(os.path.join(sys.argv[1], f)).read(rid + '.json'))
    seen = set()
    for k, v in d.items():
        if k.startswith('rate_'): continue
        src = 'detail' if k.startswith('detail_') else k
        for p, val in leaves(v['response'], src):
            if p not in seen: seen.add(p); C[p] += 1; EX.setdefault(p, val)
for p in sorted(C): print(f'{C[p]:3d} {p} = {repr(EX[p])[:50]}')
