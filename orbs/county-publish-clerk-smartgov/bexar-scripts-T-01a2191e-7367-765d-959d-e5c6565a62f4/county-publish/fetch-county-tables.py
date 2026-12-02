import json, os, subprocess, sys, concurrent.futures as cf
D = os.path.expanduser("~/bexar-data/converted/_work/publish/published-county"); os.chdir(D)
d = json.load(open("tables-root.block"))
def one(t):
    p = d["tables"][t]["parts"][0]; out = f"{t}.parquet"
    if os.path.exists(out) and os.path.getsize(out) == p["bytes"]: return t, "have"
    for attempt in range(4):
        for gw in ("https://ipfs.filebase.io", "https://gateway.pinata.cloud", "https://ipfs.io"):
            r = subprocess.run(["curl", "-fsSL", "-C", "-", "-m", "3600", "-o", out + ".part", f"{gw}/ipfs/{p['cid']['/']}"])
            if r.returncode == 0 and os.path.getsize(out + ".part") == p["bytes"]:
                os.replace(out + ".part", out); return t, f"ok {gw}"
    return t, "FAILED"
todo = [t for t in d["tables"] if not (os.path.exists(f"{t}.parquet") and os.path.getsize(f"{t}.parquet") == d["tables"][t]["parts"][0]["bytes"])]
print("to fetch", todo, flush=True)
with cf.ThreadPoolExecutor(6) as ex:
    for t, s in ex.map(one, todo): print(t, s, flush=True)
print("DONE", flush=True)
