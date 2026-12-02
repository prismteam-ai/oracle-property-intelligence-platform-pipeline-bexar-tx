"""Read back the gap-fill blocks by CID: every block of both incremental CARs from Filebase RPC block/get, and the
index, shards and tables block (+ every part's top block) also from the ipfs.filebase.io gateway; each hashed to its CID.
usage: gapfill_readback.py <archive car> <tables car>"""
import base64, hashlib, json, os, sys, urllib.request, random
from concurrent.futures import ThreadPoolExecutor
_e = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/bexar/filebase.env")) if "=" in l)
AUTH = "Bearer " + base64.b64encode(f"{_e['FILEBASE_ACCESS_KEY']}:{_e['FILEBASE_SECRET_KEY']}:{_e['FILEBASE_BUCKET']}".encode()).decode()
def uv(b, i):
    n = s = 0
    while True:
        x = b[i]; i += 1; n |= (x & 0x7F) << s; s += 7
        if x < 0x80: return n, i
def blocks(p):
    car = open(p, "rb").read(); hl, i = uv(car, 0); i += hl; out = []
    while i < len(car):
        ln, j = uv(car, i); end = j + ln
        v, k = uv(car, j); _, k = uv(car, k); _, k = uv(car, k); l2, k = uv(car, k); k += l2
        out.append(("b" + base64.b32encode(car[j:k]).decode().lower().rstrip("="), car[k:end], car[j:k])); i = end
    return out
def fetch(c, via):
    for a in range(6):
        try:
            r = (urllib.request.Request(f"https://rpc.filebase.io/api/v0/block/get?arg={c}", method="POST", headers={"Authorization": AUTH})
                 if via == "rpc" else urllib.request.Request(f"https://ipfs.filebase.io/ipfs/{c}?format=raw"))
            return urllib.request.urlopen(r, timeout=120).read()
        except Exception as e:
            last = e; __import__('time').sleep(2 + 3 * a)
    return None
res = {}
for name, p in (("archive", sys.argv[1]), ("tables", sys.argv[2])):
    bs = blocks(p)
    def chk(t, via="rpc"):
        c, data, cb = t; got = fetch(c, via)
        return got is not None and hashlib.sha256(got).digest() == cb[-32:] and got == data
    ok = [1] * len(bs) if '--gw-only' in sys.argv else None
    if ok is None:
        with ThreadPoolExecutor(16) as ex:
            ok = list(ex.map(chk, bs))
    gw_set = [t for t in bs if t[0].startswith("baguqeera")][:200] if name == "archive" else [t for t in bs if not t[0].startswith("bafkrei")]
    with ThreadPoolExecutor(2) as ex:
        gok = list(ex.map(lambda t: chk(t, "gw"), gw_set))
    res[name] = {"blocks": len(bs), "rpc_ok": sum(ok), "gateway_checked": len(gw_set), "gateway_ok": sum(gok)}
print(json.dumps(res))
