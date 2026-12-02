"""While the BCAD runner converts: delete each capture ZIP once its account has a ledger line (the originals are in
Filebase transfer/county2), and stop the runner (SIGTERM, resumable) if free disk drops below 3 GB. Logs to
~/bexar-data/converted/capture_gc.log. Exits when the runner's progress says nothing is pending or in flight.
"""
import json, os, signal, time

H = os.path.expanduser("~")
LED = f"{H}/bexar-data/converted/bcad/ledger.jsonl"
CAP = f"{H}/bexar-data/bcad/captures"
log = open(f"{H}/bexar-data/converted/capture_gc.log", "a", buffering=1)
pos, deleted = 0, 0
while True:
    if os.path.exists(LED):
        with open(LED, "rb") as f:
            f.seek(pos)
            data = f.read()
        end = data.rfind(b"\n") + 1
        pos += end
        for l in data[:end].splitlines():
            i = json.loads(l)["id"]
            p = f"{CAP}/{i[-3:].rjust(3, '0')}/{i}.zip"
            try:
                os.remove(p); deleted += 1
            except FileNotFoundError:
                pass
    s = os.statvfs(H)
    free = s.f_bavail * s.f_frsize / 1e9
    log.write(f"{time.strftime('%H:%M:%S')} deleted {deleted} free {free:.1f} GB\n")
    if free < 3:
        lock = json.load(open(f"{H}/bexar-data/converted/runner.lock"))
        os.kill(int(lock["pid"]), signal.SIGTERM)
        log.write("FREE < 3 GB: runner stopped\n")
        break
    try:
        t = json.load(open(f"{H}/bexar-data/converted/progress.json"))["tracks"]["bcad"]
        if t["pending"] == 0 and t["in_flight"] == 0 and t["converted"] > 700000:
            break
    except Exception:
        pass
    time.sleep(60)
while True:
    time.sleep(3600)
