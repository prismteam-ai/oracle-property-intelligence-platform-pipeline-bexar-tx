#!/usr/bin/env python3
"""Pin #215's roots in our bucket with Filebase RPC pin/add (recursive), bottom-up so each call only walks new
blocks: changed shards, then the index (archive root), then the new table parts, then the tables root. Each pin is
confirmed by pin/ls (recursive). Never unpins, aborts or deletes. usage: pin215_add.py <pieces.json>"""
import base64, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

_e = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/bexar/filebase.env")) if "=" in l)
AUTH = "Bearer " + base64.b64encode(f"{_e['FILEBASE_ACCESS_KEY']}:{_e['FILEBASE_SECRET_KEY']}:{_e['FILEBASE_BUCKET']}".encode()).decode()
log = lambda *a: print(time.strftime("%H:%M:%SZ", time.gmtime()), *a, flush=True)


def rpc(path, timeout):
    req = urllib.request.Request("https://rpc.filebase.io/api/v0/" + path, method="POST", headers={"Authorization": AUTH})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def pinned(c):
    s, b = rpc(f"pin/ls?arg={c}&type=all", 60)
    return s == 200 and '"recursive"' in b


def pin(c, timeout=1800):
    for a in range(6):
        if pinned(c):
            return True
        t = time.time()
        try:
            s, b = rpc(f"pin/add?arg={c}&recursive=true", timeout)
            log("pin/add", c[:20], s, b[:160].replace("\n", " "), f"{time.time() - t:.0f}s")
        except Exception as e:
            log("pin/add", c[:20], "error", e, f"{time.time() - t:.0f}s")
        if pinned(c):
            return True
        time.sleep(10 + 20 * a)
    return False


pieces = json.load(open(sys.argv[1]))
ONLY = sys.argv[2].split(",") if len(sys.argv) > 2 else None
groups = [("shards", [p["root"] for p in pieces if "-shard" in p["file"]]),
          ("archive root", [p["root"] for p in pieces if "-index-" in p["file"]]),
          ("table parts", [p["root"] for p in pieces if "-part-" in p["file"]]),
          ("tables root", [p["root"] for p in pieces if "-tables-" in p["file"]])]
for name, cids in [g for g in groups if ONLY is None or g[0] in ONLY]:
    log(name, len(cids), "to pin")
    with ThreadPoolExecutor(8 if len(cids) > 1 else 1) as ex:
        ok = list(ex.map(pin, cids))
    log(name, f"{sum(ok)}/{len(cids)} pinned recursively")
    if not all(ok):
        log("STOP:", name, "not all pinned:", [c for c, o in zip(cids, ok) if not o][:5])
        sys.exit(1)
log("DONE", json.dumps({n: c if len(c) > 1 else c[0] for n, c in groups if len(c) == 1}))
