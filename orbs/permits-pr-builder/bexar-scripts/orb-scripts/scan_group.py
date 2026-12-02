"""Scan a PI group dir: for given parcel ids, list which given permit numbers each property's ZIP holds. usage: <group> <pids,> <permits,>"""
import json, os, sys, zipfile
from multiprocessing import Pool
G, P, N = sys.argv[1], set(sys.argv[2].split(",")), set(sys.argv[3].split(","))
def one(n):
    try:
        z = zipfile.ZipFile(os.path.join(G, n)); nl = z.namelist()
        pj = next((x for x in nl if x.endswith("/parcel.json")), None)
        if not pj: return None
        pid = str(json.loads(z.read(pj)).get("parcel_identifier"))
        if pid not in P: return None
        found = set()
        for x in nl:
            if x.endswith(".json"):
                t = z.read(x).decode(errors="ignore")
                found |= {k for k in N if f'"{k}"' in t}
        return pid, n, sorted(found)
    except Exception as e:
        return None
with Pool(14) as p:
    for r in p.imap_unordered(one, os.listdir(G), chunksize=500):
        if r: print(*r, flush=True)
