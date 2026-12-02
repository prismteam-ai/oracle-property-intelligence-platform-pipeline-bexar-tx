"""Check capture zips against receipts: every receipt has its zip, sha256 and size match, no extra zips.
usage: check_zips.py <captures_dir> <receipts.jsonl> [more receipts...]"""
import hashlib, json, os, sys
from concurrent.futures import ProcessPoolExecutor

cap = sys.argv[1]
want = {}
for rp in sys.argv[2:]:
    for line in open(rp):
        r = json.loads(line)
        if r.get("status") == "captured" or "sha256" in r:
            want[r["request_identifier"]] = (r.get("sha256"), r.get("bytes"))

def chk(item):
    i, (sha, size) = item
    p = os.path.join(cap, i[-3:].rjust(3, "0") if len(i) < 3 else i[-3:], f"{i}.zip")
    try:
        b = open(p, "rb").read()
    except FileNotFoundError:
        return (i, "missing")
    if size is not None and len(b) != size:
        return (i, f"size {len(b)} != {size}")
    if sha and hashlib.sha256(b).hexdigest() != sha:
        return (i, "sha256 mismatch")
    return None

have = set()
for d in os.listdir(cap):
    for f in os.listdir(os.path.join(cap, d)):
        have.add(f[:-4])
with ProcessPoolExecutor(16) as ex:
    bad = [x for x in ex.map(chk, want.items(), chunksize=2000) if x]
extra = have - set(want)
print(json.dumps({"receipts": len(want), "zips": len(have), "bad": len(bad), "bad_sample": bad[:10],
                  "extra_zips": len(extra), "extra_sample": sorted(extra)[:10]}))
