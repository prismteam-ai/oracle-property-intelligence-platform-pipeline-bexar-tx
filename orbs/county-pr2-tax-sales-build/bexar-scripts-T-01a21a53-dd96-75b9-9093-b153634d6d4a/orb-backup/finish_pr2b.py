#!/usr/bin/env python3
"""County PR #2b, tables and checks without waiting for the archive import (as finish_tables.py did for #190):
stream_pr2b.py completes bexar-county-pr2b.car first and then blocks on the .import.car CompleteMultipartUpload (hours on
Filebase for #190). Once the .car object exists and the counts gate has passed: check its size and ETag against every
part, take the 16 per-chunk tables (moved away, so stream_pr2b.py's own tables step stops instead of racing), merge them
(merge_tables.py), build and upload the tables import CAR (retried), wait for its pin, fetch the tables block and every
part by CID (hash-checked, as verify-roots does), check the archive file's pin, write the page entry and pr2b-final.json.
Stops (FINISH-FAILED) on any failed check. usage: finish_pr2b.py
"""
import base64, glob, hashlib, json, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

H = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = f"{H}/bexar-data/converted/_work/publish/county/pr2b"
SCHEMA = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
KEY = "atlas/TX/bexar/county"
CARKEY = f"{KEY}/bexar-county-pr2b.car"
N = 16
AFTER = 751360
LOG = open(f"{OUT}/finish.log", "a", buffering=1)
if os.path.exists(f"{OUT}/FINISH-DONE") or os.path.exists(f"{OUT}/FINISH-FAILED"):
    while True:
        time.sleep(3600)


def say(m):
    LOG.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + m + "\n")


def fail(m):
    say("FAILED: " + m)
    open(f"{OUT}/FINISH-FAILED", "w").write(m + "\n")
    sys.exit(1)


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    return p.returncode, p.stdout, p.stderr


def md5(*paths):
    h = hashlib.md5()
    for p in paths:
        with open(p, "rb") as f:
            while b := f.read(1 << 24):
                h.update(b)
    return h.hexdigest()


# wait for the counts gate and the .car object
say("waiting for the counts gate and the .car object")
while True:
    if os.path.exists(f"{OUT}/PIPELINE-FAILED"):
        fail("stream_pr2b failed: " + open(f"{OUT}/PIPELINE-FAILED").read()[-400:])
    m = re.search(r"counts add up (\{.*\}); root (\S+)", open(f"{OUT}/pipeline.log").read())
    if m:
        try:
            q = mpu.head(CARKEY)
            break
        except RuntimeError:
            pass
    time.sleep(30)
counts, ROOT = json.loads(m.group(1)), m.group(2)
S = json.load(open(f"{OUT}/state.json"))
car_parts = sorted(S["parts"]["car"].values(), key=lambda p: p["n"])
body = sum(c["body_bytes"] for c in S["chunks"].values())
total = os.path.getsize(f"{OUT}/header.bin") + body + os.path.getsize(f"{OUT}/index.bin")
p1 = md5(f"{OUT}/header.bin", f"{OUT}/part1-body.bin")
pl = md5(f"{OUT}/index.bin")
etags = [p1] + [p["etag"] for p in car_parts] + [pl]
want = hashlib.md5(b"".join(bytes.fromhex(e) for e in etags)).hexdigest() + f"-{len(etags)}"
say(f"car object {json.dumps(q)}; want {total} bytes etag {want}")
if q["bytes"] != total or q["etag"] != want:
    fail(f"car object {q['bytes']} bytes etag {q['etag']}, want {total} {want}")

# per-chunk tables, taken away from stream_pr2b.py
for k in range(N):
    if not os.path.exists(f"{OUT}/tables-{k:03d}.ok"):
        fail(f"tables of chunk {k} not exported")
src = f"{OUT}/tsrc"
os.makedirs(src, exist_ok=True)
for k in range(N):
    if os.path.isdir(f"{OUT}/tables-{k:03d}"):
        os.replace(f"{OUT}/tables-{k:03d}", f"{src}/tables-{k:03d}")
TD = f"{OUT}/tables-merged"


def uvr(b, i):
    n = sh = 0
    while True:
        x = b[i]; i += 1; n |= (x & 0x7F) << sh; sh += 7
        if x < 0x80:
            return n, i


if os.path.exists(f"{TD}/tables.car") and not any(f.endswith(".parquet") for _, _, fs in os.walk(src) for f in fs):
    # merge_tables.py already finished (it writes tables.car last); its inputs are consumed, so read its result back
    b = open(f"{TD}/tables.car", "rb").read()
    hl, i = uvr(b, 0); i += hl
    sl, j = uvr(b, i)
    cb, doc = b[j:j + 37], b[j + 37:j + sl]
    if hashlib.sha256(doc).digest() != cb[5:]:
        fail("tables.car block does not hash to its CID")
    d = json.loads(doc)
    tcid = "b" + base64.b32encode(cb).decode().lower().rstrip("=")
    mt = {"root": tcid, "countyRoot": d["county_root"]["/"], "parts": sum(len(t["parts"]) for t in d["tables"].values()),
          "tables": {n: {"rows": t["rows"], "parts": len(t["parts"])} for n, t in d["tables"].items()}}
    say("merge_tables had finished; result read from tables.car")
else:
    shutil.rmtree(TD, ignore_errors=True)
    c, o, e = run([sys.executable, "-I", f"{HERE}/merge_tables.py", ROOT, TD, str(1 << 30), "--consume"] + [f"{src}/tables-{k:03d}" for k in range(N)])
    if c:
        fail("merge_tables: " + (o + e)[-800:])
    mt = json.loads(o.strip().splitlines()[-1])
TROOT = mt["root"]
if mt["countyRoot"] != ROOT or mt["tables"]["properties"]["rows"] != AFTER:
    fail(f"tables check: county root {mt['countyRoot']}, properties rows {mt['tables']['properties']['rows']}")
say(f"tables root {TROOT}: {len(mt['tables'])} tables, {mt['parts']} parts")

# car-publication.md: `elephant-cli upload <tables-dir>` adds every part to the node (its CID must equal the index's),
# imports the tiny tables.car, reads the tables root back from the gateway
env = {**os.environ, **{k: mpu.env_fb[k] for k in ("FILEBASE_ACCESS_KEY", "FILEBASE_SECRET_KEY", "FILEBASE_BUCKET")},
       "ELEPHANT_SCHEMA_CACHE_DIR": f"{H}/bexar-data/converted/_work/schema-cache-pinned"}
for attempt in range(3):
    t0 = time.time()
    c, o, e = run([f"{H}/bexar-data/bin/elephant-cli", "--json", "upload", TD, "--api", "https://rpc.filebase.io", "--timeout", "1800",
                   "--output-json", f"{OUT}/tables-upload.json"], env=env)
    if c == 0:
        break
    say(f"tables upload attempt {attempt + 1} failed: {(o + e)[-400:]}")
else:
    fail("tables upload: " + (o + e)[-400:])
tc = json.load(open(f"{OUT}/tables-upload.json"))
tc["seconds"] = round(time.time() - t0)
say(f"tables upload {json.dumps(tc)[:600]}")
if TROOT not in json.dumps(tc) or ROOT not in json.dumps(tc):
    fail(f"tables upload summary does not name the tables root and the county root: {json.dumps(tc)[:400]}")

e_ = mpu.env_fb
auth = base64.b64encode(f"{e_['FILEBASE_ACCESS_KEY']}:{e_['FILEBASE_SECRET_KEY']}:{mpu.BUCKET}".encode()).decode()


def pinned(cid):
    c, o, e = run(["curl", "-sS", "-m", "120", "-X", "POST", "-H", f"Authorization: Bearer {auth}",
                   f"https://rpc.filebase.io/api/v0/pin/ls?arg={cid}&type=all"])
    return "recursive" in o


for i in range(60):
    if pinned(TROOT):
        break
    time.sleep(30)
tpin = pinned(TROOT)
say(f"tables root pin/ls recursive: {tpin}")

PRE = {0x0129: bytes([1, 0xa9, 2, 0x12, 0x20]), 0x55: bytes([1, 0x55, 0x12, 0x20]), 0x70: bytes([1, 0x70, 0x12, 0x20])}


def fetch(cid, code):
    for attempt in range(8):
        p = subprocess.run(["curl", "-fsS", "-m", "300", f"https://ipfs.filebase.io/ipfs/{cid}?format=raw"], capture_output=True)
        if p.returncode == 0:
            got = "b" + base64.b32encode(PRE[code] + hashlib.sha256(p.stdout).digest()).decode().lower().rstrip("=")
            if got != cid:
                fail(f"{cid} hashes to {got}")
            return p.stdout
        time.sleep(30)
    return None


tb = fetch(TROOT, 0x0129)
if tb is None:
    fail("tables block not served by ipfs.filebase.io")
t = json.loads(tb)
if t["label"] != "CountyTables" or t["county_root"]["/"] != ROOT:
    fail("tables block label/county_root")
missing, n = [], 0
for name, v in t["tables"].items():
    for i, p in enumerate(v["parts"]):
        cid = p["cid"]["/"]
        if fetch(cid, 0x70 if cid.startswith("bafy") else 0x55) is None:
            missing.append(f"{name}/{i}")
        n += 1
if missing:
    fail(f"parts not served: {missing}")
say(f"tables block and all {n} parts fetched by CID and hash-checked")

cq = q["metadata"]["cid"]
if cq.startswith("Qm"):
    A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    num = 0
    for ch in cq:
        num = num * 58 + A.index(ch)
    CAR_CID = "b" + base64.b32encode(bytes([1, 0x70]) + num.to_bytes(34, "big")).decode().lower().rstrip("=")
else:
    CAR_CID = cq
for i in range(40):
    if pinned(CAR_CID) and mpu.head(CARKEY)["metadata"].get("pinning-status") == "pinned":
        break
    time.sleep(30)
carpin = pinned(CAR_CID)
say(f"archive file {CAR_CID} ({cq}) {q['bytes']} bytes, pin/ls recursive {carpin}")
if not carpin:
    fail("archive file not pinned")
# header and CountyIndex served by the gateway
c, o, e = run(["curl", "-fsS", "-m", "120", "-r", "0-59", "-o", f"{OUT}/rb-head.bin", f"https://ipfs.filebase.io/ipfs/{CAR_CID}"])
if c or open(f"{OUT}/rb-head.bin", "rb").read() != open(f"{OUT}/header.bin", "rb").read()[:60]:
    fail("gateway header readback")
il = os.path.getsize(f"{OUT}/index.bin")
c, o, e = run(["curl", "-fsS", "-m", "120", "-r", f"{total - il}-{total - 1}", "-o", f"{OUT}/rb-index.bin", f"https://ipfs.filebase.io/ipfs/{CAR_CID}"])
if c or open(f"{OUT}/rb-index.bin", "rb").read() != open(f"{OUT}/index.bin", "rb").read():
    fail("gateway CountyIndex readback")
say("archive file header and CountyIndex read back from ipfs.filebase.io byte-identical")

c, o, e = run(["git", "-C", f"{H}/atlas", "show", "c7a6581:counties/TX/bexar.json"])
pg = json.loads(o)
pg["groups"]["county"] = {"cid": ROOT, "schema": SCHEMA, "tables": TROOT, "car": CAR_CID}
open(f"{OUT}/bexar.json", "w").write(json.dumps(pg, indent=2) + "\n")
R = {"root": ROOT, "counts": counts, "car_bytes": total, "car_parts": len(etags), "car_etag": q["etag"], "car_cid": CAR_CID,
     "car_cid_v0": cq, "tables": mt, "tables_car": tc, "tables_pinned": tpin, "page_entry": pg["groups"]["county"]}
json.dump(R, open(f"{OUT}/pr2b-final.json", "w"), indent=1)
say("DONE")
open(f"{OUT}/FINISH-DONE", "w").write("ok\n")
