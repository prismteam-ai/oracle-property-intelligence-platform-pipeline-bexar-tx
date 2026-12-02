"""Upload ~/pr2b-tables-car/tables.import.car as one import=car multipart upload. Resumable: the UploadId and
finished parts are kept in STATE, so a restart reuses the same upload. Never aborts. CompleteMultipartUpload is
retried on the same UploadId (up to 8 tries, backoff 5 s doubling to 120 s, 30-min idle read timeout)."""
import hashlib, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

SRC = os.path.expanduser("~/pr2b-tables-car/tables.import.car")
KEY = "atlas/TX/bexar/county/baguqeerappfksz5tjhlfbky3fns5qbikmzqyk4ss2w7huww2t7ohivwcefka.tables.import.car"
PART = 128 << 20
STATE = "/tmp/tables-upload/state.json"
TMP = "/tmp/tables-upload/parts"
os.makedirs(TMP, exist_ok=True)
log = lambda *a: print(time.strftime("%H:%M:%SZ", time.gmtime()), *a, flush=True)

size = os.path.getsize(SRC)
count = -(-size // PART)
st = json.load(open(STATE)) if os.path.exists(STATE) else {}
if not st.get("uid"):
    st = {"uid": mpu.create(KEY, "import=car"), "parts": {}}
    json.dump(st, open(STATE, "w"))
log("upload", st["uid"], "parts", count, "done", len(st["parts"]))


def one(n):
    path = f"{TMP}/{n}"
    with open(SRC, "rb") as f, open(path, "wb") as o:
        f.seek((n - 1) * PART); o.write(f.read(PART))
    try:
        for attempt in range(5):
            try:
                return mpu.upload_part(KEY, st["uid"], n, path)
            except RuntimeError as e:
                log("part", n, "attempt", attempt + 1, str(e)[-200:]); time.sleep(10 * 2 ** attempt)
        raise RuntimeError(f"part {n} failed 5 times")
    finally:
        os.unlink(path)


todo = [n for n in range(1, count + 1) if str(n) not in st["parts"]]
with ThreadPoolExecutor(8) as ex:
    for fut in as_completed([ex.submit(one, n) for n in todo]):
        p = fut.result(); st["parts"][str(p["n"])] = p
        json.dump(st, open(STATE + ".tmp", "w")); os.replace(STATE + ".tmp", STATE)
        if len(st["parts"]) % 10 == 0 or len(st["parts"]) == count: log("uploaded", len(st["parts"]), "/", count)

parts = sorted(st["parts"].values(), key=lambda p: p["n"])
assert [p["n"] for p in parts] == list(range(1, count + 1)) and sum(p["size"] for p in parts) == size
doc = json.dumps({"Parts": [{"PartNumber": p["n"], "ETag": '"' + p["etag"] + '"'} for p in parts]})
want = hashlib.md5(b"".join(bytes.fromhex(p["etag"]) for p in parts)).hexdigest() + f"-{count}"
wait = 60
for attempt in range(1, 13):
    log("complete attempt", attempt)
    r = subprocess.run([mpu.S3, "--cli-read-timeout", "1800", "--cli-connect-timeout", "60", "s3api", "complete-multipart-upload",
                        "--bucket", mpu.BUCKET, "--key", KEY, "--upload-id", st["uid"], "--multipart-upload", doc, "--output", "json"],
                       capture_output=True, text=True, env={**os.environ, "AWS_MAX_ATTEMPTS": "1"})
    out = (r.stdout + r.stderr).replace(mpu.BUCKET, "<bucket>")
    if r.returncode == 0:
        got = json.loads(r.stdout).get("ETag", "").strip('"')
        log("COMPLETED etag", got, "expected", want, "OK" if got == want else "MISMATCH"); sys.exit(0 if got == want else 4)
    log("rc", r.returncode, out.replace("\n", " ")[-400:])
    if "NoSuchUpload" in out and attempt > 1:
        log("NoSuchUpload after an earlier attempt: check HEAD"); sys.exit(5)
    if not any(s in out for s in ("ServiceUnavailable", "InternalError", "SlowDown", "50", "timed out", "Read timeout", "Connection", "aborted", "Bad Gateway", "502")):
        log("FINAL"); sys.exit(2)
    if attempt < 12: time.sleep(wait); wait = min(600, wait * 2)
log("GAVE_UP"); sys.exit(3)
