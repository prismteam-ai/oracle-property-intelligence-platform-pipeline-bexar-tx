"""Gap fill step 1: fetch the 4,000 changed properties of #197 (Seed DAG as CAR, packed County root raw) from the
Filebase gateway, every block hash-checked, into one CAR body + hash-CSV for unpack_chunk.py.
usage: gapfill_fetch.py <pids.txt> <out dir>"""
import base64, csv, glob, hashlib, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import pyarrow.parquet as pq

RPC = "https://rpc.filebase.io/api/v0/"
_e = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/bexar/filebase.env")) if "=" in l)
AUTH = "Bearer " + base64.b64encode(f"{_e['FILEBASE_ACCESS_KEY']}:{_e['FILEBASE_SECRET_KEY']}:{_e['FILEBASE_BUCKET']}".encode()).decode()
SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
COUNTY = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
B = "/home/user/bexar-data/converted/_work/publish/county/pr2b/tables-merged/"
pids = [l.strip() for l in open(sys.argv[1]) if l.strip()]
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
pc = {r["parcel_identifier"]: r["property_cid"] for r in pq.read_table(glob.glob(B + "property/*.parquet")[0], columns=["parcel_identifier", "property_cid"]).to_pylist()}
props = {r["property_cid"]: r for r in pq.read_table(glob.glob(B + "properties/*.parquet")[0]).to_pylist()}


def uv(b, i):
    n = s = 0
    while True:
        x = b[i]; i += 1; n |= (x & 0x7F) << s; s += 7
        if x < 0x80:
            return n, i


def enc(n):
    o = bytearray()
    while True:
        x = n & 0x7F; n >>= 7
        o.append(x | 0x80 if n else x)
        if not n:
            return bytes(o)


def cid_bytes(c):
    return base64.b32decode(c[1:].upper() + "=" * (-len(c[1:]) % 8))


def get(path):
    for a in range(8):
        try:
            req = (urllib.request.Request("https://ipfs.filebase.io/ipfs/" + path[3:]) if path.startswith("gw:")
                   else urllib.request.Request(RPC + path, method="POST", headers={"Authorization": AUTH}))
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            last = e; print("retry", a, path[:60], e, file=sys.stderr, flush=True); time.sleep(min(30, 1 + a * 3))
    raise RuntimeError(f"{path}: {last}")


def check(cb, data):
    # CIDv1: version, codec, multihash (sha2-256)
    v, k = uv(cb, 0); codec, k = uv(cb, k); hc, k = uv(cb, k); hl, k = uv(cb, k)
    if hc != 0x12 or cb[k:k + hl] != hashlib.sha256(data).digest():
        raise RuntimeError("block does not hash to its CID")


def one(pid):
    p = pc[pid]; c = props[p][COUNTY]
    secs = []; seen = set()
    def walk(cid):
        if cid in seen:
            return
        seen.add(cid)  # Seed DAG, pre-order like the gateway CAR; dag-json links are {"/": cid}
        data = get(f"block/get?arg={cid}"); cb = cid_bytes(cid); check(cb, data)
        secs.append(enc(len(cb) + len(data)) + cb + data)
        def links(o):
            if isinstance(o, dict):
                if set(o) == {"/"} and isinstance(o["/"], str):
                    yield o["/"]
                else:
                    for v in o.values():
                        yield from links(v)
            elif isinstance(o, list):
                for v in o:
                    yield from links(v)
        if cid.startswith("baguqeera"):
            for l in links(json.loads(data)):
                walk(l)
    walk(p)
    raw = get(f"block/get?arg={c}")
    cb = cid_bytes(c); check(cb, raw)
    secs.append(enc(len(cb) + len(raw)) + cb + raw)
    return pid, p, c, b"".join(secs)


with open(f"{out}/body.bin", "wb") as bf, open(f"{out}/chunk.csv", "w", newline="") as cf, ThreadPoolExecutor(16) as ex:
    w = csv.writer(cf); w.writerow(["propertyCid", "dataGroupCid", "dataCid"])
    n = 0
    for pid, p, c, data in ex.map(one, pids):
        bf.write(data); w.writerow([p, SEED, props[p][SEED]]); w.writerow([p, COUNTY, c]); n += 1
        if n % 100 == 0:
            print("fetched", n, flush=True)
print(json.dumps({"properties": n}), flush=True)
