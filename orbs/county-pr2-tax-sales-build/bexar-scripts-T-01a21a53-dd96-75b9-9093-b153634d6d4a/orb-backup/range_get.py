"""Download bytes [start, end) of the PR #2 car file from https://ipfs.filebase.io by its CID (Filebase S3 ranged GETs
stall on this object) to <out> in 128 MiB ranged GETs, 8 at a time, each retried on failure and
checked for its exact length. usage: range_get.py <car cid> <start> <end> <out>"""
import concurrent.futures as cf, os, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

key, start, end, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
STEP = 128 << 20
with open(out, "wb") as f:
    f.truncate(end - start)


def one(a):
    b = min(a + STEP, end)
    tmp = f"{out}.{a}"
    for attempt in range(8):
        p = subprocess.run(["curl", "-fsS", "-m", "600", "-r", f"{a}-{b - 1}", "-o", tmp, f"https://ipfs.filebase.io/ipfs/{key}"],
                           capture_output=True, text=True)
        if p.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) == b - a:
            with open(tmp, "rb") as s, open(out, "r+b") as f:
                f.seek(a - start); f.write(s.read())
            os.remove(tmp)
            return b - a
        time.sleep(10 * (attempt + 1))
    raise SystemExit(f"range {a}-{b} failed: {p.stderr[-300:]}")


with cf.ThreadPoolExecutor(8) as ex:
    n = sum(ex.map(one, range(start, end, STEP)))
print(n)
