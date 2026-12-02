"""Filebase Kubo RPC add of one file: does its CID equal merge_tables.py's unixfs_cid, and how fast? usage: rpc_add_test.py <file>"""
import sys, os, json, base64, hashlib, subprocess, time
f = sys.argv[1]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "merge_tables.py")).read()
ns = {"hashlib": hashlib}
exec(compile(src[src.index("# ---- CIDs"):src.index("# ---- the CLI's writer")], "m", "exec"), ns)
want = ns["unixfs_cid"](f)
e = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/bexar/filebase.env")) if "=" in l)
auth = base64.b64encode(f"{e['FILEBASE_ACCESS_KEY']}:{e['FILEBASE_SECRET_KEY']}:{e['FILEBASE_BUCKET']}".encode()).decode()
t = time.time()
p = subprocess.run(["curl", "-sS", "-m", "900", "-X", "POST", "-H", f"Authorization: Bearer {auth}", "-F", f"file=@{f}",
                    "https://rpc.filebase.io/api/v0/add?cid-version=1&raw-leaves=true&pin=true&quieter=true"], capture_output=True, text=True)
dt = time.time() - t
mb = os.path.getsize(f) / 1e6
print(json.dumps({"want": want, "got": p.stdout.strip()[:300], "err": p.stderr[-200:], "s": round(dt, 1), "MBps": round(mb / dt, 1)}))
