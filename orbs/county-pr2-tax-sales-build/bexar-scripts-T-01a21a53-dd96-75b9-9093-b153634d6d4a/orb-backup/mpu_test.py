#!/usr/bin/env python3
"""Proof for the streamed county CAR: hash <n> BCAD props once (single-run CAR) and in chunks of <sizes>, upload the
chunk parts out of order as an S3 multipart upload (+ an import=car copy), complete, download, compare sha256.
usage: mpu_test.py <workdir> <n> <chunk size> [<key prefix>]"""
import hashlib, json, os, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

H = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
CLI = f"{H}/bexar-data/bin/elephant-cli"
ENV = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": f"{H}/bexar-data/converted/_work/schema-cache-pinned", "ELEPHANT_OFFLINE": "1"}
wd, n, size = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
prefix = sys.argv[4] if len(sys.argv) > 4 else "atlas/TX/bexar/county/_mputest"
shutil.rmtree(wd, ignore_errors=True)
os.makedirs(f"{wd}/all")
props = f"{H}/bexar-data/converted/bcad/props"
names = []
for s in sorted(os.listdir(props)):
    for f in sorted(os.listdir(f"{props}/{s}")):
        names.append((f, f"{props}/{s}/{f}"))
        if len(names) >= n * 3:
            break
    if len(names) >= n * 3:
        break
names = sorted(names)[:n]
for f, p in names:
    os.link(p, f"{wd}/all/{f}")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while b := fh.read(1 << 24):
            h.update(b)
    return h.hexdigest()


def hash_dir(d, tag):
    p = subprocess.run([CLI, "--json", "hash", d, "--output-zip", f"{wd}/z-{tag}", "--output-csv", f"{wd}/{tag}.csv",
                        "--output-car", f"{wd}/{tag}.car"], capture_output=True, text=True, env=ENV)
    doc = json.loads(p.stdout)
    shutil.rmtree(f"{wd}/z-{tag}")
    if p.returncode or not doc.get("ok") or doc.get("not_packed"):
        raise SystemExit(f"hash {tag}: {p.stdout[-400:]} {p.stderr[-400:]}")
    return doc["car"]["root"]


single_root = hash_dir(f"{wd}/all", "single")
single_sha = sha(f"{wd}/single.car")
files = sorted(os.listdir(f"{wd}/all"))
chunks = [files[i:i + size] for i in range(0, len(files), size)]
info = []
for k, part in enumerate(chunks):
    os.makedirs(f"{wd}/in{k}")
    for f in part:
        os.link(f"{wd}/all/{f}", f"{wd}/in{k}/{f}")
    r = hash_dir(f"{wd}/in{k}", f"c{k}")
    b = json.loads(subprocess.run(["node", f"{HERE}/car-parts.mjs", "body", f"{wd}/c{k}.car", r], capture_output=True, text=True, check=True, cwd=HERE).stdout)
    info.append({"root": r, **b})
args = ["node", f"{HERE}/car-parts.mjs", "index", "5000", f"{wd}/header.bin", f"{wd}/index.bin"]
for k in range(len(chunks)):
    args += [f"{wd}/c{k}.csv", info[k]["root"]]
idx = json.loads(subprocess.run(args, capture_output=True, text=True, check=True, cwd=HERE).stdout)
assert idx["root"] == single_root, (idx, single_root)


def body(k, out, header=None):
    with open(out, "wb") as o, open(f"{wd}/c{k}.car", "rb") as i:
        if header:
            o.write(open(header, "rb").read())
        i.seek(info[k]["start"])
        left = info[k]["end"] - info[k]["start"]
        while left:
            b = i.read(min(left, 1 << 24)); o.write(b); left -= len(b)


keys = {"car": f"{prefix}/{single_root}.car", "import": f"{prefix}/{single_root}.import.car"}
uids = {"car": mpu.create(keys["car"]), "import": mpu.create(keys["import"], "import=car")}
parts = {"car": [], "import": []}
order = list(range(1, len(chunks))) + ["last", 0]  # chunks 1.. first, then the CountyIndex part, part 1 last
for k in order:
    if k == "last":
        n_, path = len(chunks) + 1, f"{wd}/index.bin"
    else:
        n_, path = k + 1, f"{wd}/part{k}.bin"
        body(k, path, f"{wd}/header.bin" if k == 0 else None)
    for t in ("car", "import"):
        parts[t].append(mpu.upload_part(keys[t], uids[t], n_, path))
res = {t: mpu.complete(keys[t], uids[t], parts[t]) for t in ("car", "import")}
heads = {t: mpu.head(keys[t]) for t in ("car", "import")}
subprocess.run([mpu.S3, "s3", "cp", f"s3://{mpu.BUCKET}/{keys['car']}", f"{wd}/back.car", "--only-show-errors"], check=True)
back_sha = sha(f"{wd}/back.car")
out = {"properties": n, "chunks": [len(c) for c in chunks], "root": single_root, "single_bytes": os.path.getsize(f"{wd}/single.car"),
       "single_sha256": single_sha, "object_sha256": back_sha, "identical": back_sha == single_sha,
       "parts_sum": res["car"]["bytes"], "heads": heads, "complete": res, "import_cid_is_root": heads["import"]["metadata"].get("cid") == single_root}
print(json.dumps(out, indent=1))
