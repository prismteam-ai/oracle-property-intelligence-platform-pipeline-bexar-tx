#!/usr/bin/env python3
"""County PR #2, tables without waiting for the archive import (Utku, 2026-11-27 ~06:55Z): use the merged tables from
merge_tables.py (dry run, ~/mtdry), build the tables import CAR, upload it (import=car), wait for the tables root to pin,
fetch the tables block and every part's top block by CID from ipfs.filebase.io (hash-checked, as verify-roots does), and
write the Atlas page entry plus pr2-final.json for pr_body.py. Stops (FINISH-FAILED) on any failed check.
usage: finish_tables.py
"""
import base64, hashlib, json, os, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

H = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = f"{H}/bexar-data/converted/_work/publish/county/pr2s"
TD = f"{H}/mtdry"
ROOT = "baguqeeraj24hkjxrgccslfsxfsognkivbd4g66ubntxni7n6bedyy5fndgra"
SCHEMA = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
KEY = "atlas/TX/bexar/county"
LOG = open(f"{OUT}/finish.log", "a", buffering=1)
if os.path.exists(f"{OUT}/FINISH-DONE") or os.path.exists(f"{OUT}/FINISH-FAILED"):
    while True:  # never rerun on the service's restart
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


# merged tables
while not os.path.exists("/tmp/mtdry/out.json") or '"root"' not in open("/tmp/mtdry/out.json").read():
    st = run(["amp", "orb", "service", "list"])[1]
    if "tables-dry" not in st or "running" not in [l for l in st.splitlines() if "tables-dry" in l][0]:
        if '"root"' not in open("/tmp/mtdry/out.json").read():
            fail("tables merge ended without a root: " + open("/tmp/mtdry/err.log").read()[-600:])
    time.sleep(20)
mt = json.loads(open("/tmp/mtdry/out.json").read().strip().splitlines()[-1])
TROOT = mt["root"]
run(["amp", "orb", "service", "stop", "tables-dry"])  # it would rerun the merge on restart
if mt["countyRoot"] != ROOT or mt["tables"]["properties"]["rows"] != 748618:
    fail(f"tables check: county root {mt['countyRoot']}, properties rows {mt['tables']['properties']['rows']}")
say(f"tables root {TROOT}: {len(mt['tables'])} tables, {mt['parts']} parts")

# tables import CAR
car = f"{H}/tables-import.car"
c, o, e = run(["node", f"{HERE}/tables-car.mjs", TD, TROOT, car], cwd=HERE)
if c:
    fail("tables-car: " + e[-600:])
tc = json.loads(o.strip().splitlines()[-1])
say(f"tables import CAR {json.dumps(tc)}")
TKEY = f"{KEY}/{TROOT}.tables.import.car"
c, o, e = run([mpu.S3, "s3", "cp", car, f"s3://{mpu.BUCKET}/{TKEY}", "--only-show-errors", "--metadata", "import=car"])
if c:
    fail("tables upload: " + e[-400:])
h = mpu.head(TKEY)
say(f"tables object {json.dumps(h)}")
if h["bytes"] != os.path.getsize(car) or h["metadata"].get("cid") != TROOT:
    fail(f"tables object: {h}")

# pin/ls, then everything CI fetches by CID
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

# the single-file archive
q = mpu.head(f"{KEY}/bexar-county-pr2.car")
cq = q["metadata"]["cid"]
A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
num = 0
for ch in cq:
    num = num * 58 + A.index(ch)
CAR_CID = "b" + base64.b32encode(bytes([1, 0x70]) + num.to_bytes(34, "big")).decode().lower().rstrip("=")
carpin = pinned(CAR_CID)
say(f"archive file {CAR_CID} ({cq}) {q['bytes']} bytes, pin/ls recursive {carpin}")
if not carpin or q["metadata"].get("pinning-status") != "pinned":
    fail("archive file not pinned")

R = json.load(open(f"{OUT}/PR2.json"))
S = json.load(open(f"{OUT}/state.json"))
R["car"] = {"root": ROOT, "properties": 748618, "shards": 150}
R["car_bytes"] = q["bytes"]
R["complete"] = {"car": {"parts": len(S["parts"]["car"]) + 2, "etag": q["etag"]}}
R["tables"] = mt
R["tables_car"] = tc
R["tables_pinned"] = tpin
R["car_cid"] = CAR_CID
R["page_entry"] = {"cid": ROOT, "schema": SCHEMA, "tables": TROOT, "car": CAR_CID}
json.dump(R, open(f"{OUT}/pr2-final.json", "w"), indent=1)
os.remove(car)
say("DONE")
open(f"{OUT}/FINISH-DONE", "w").write("ok\n")
