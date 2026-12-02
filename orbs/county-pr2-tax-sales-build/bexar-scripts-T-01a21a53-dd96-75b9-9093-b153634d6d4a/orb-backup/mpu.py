"""S3 multipart helpers over s3.sh (aws s3api with the Filebase endpoint). Parts may be uploaded in any order; each
upload_part returns (ETag, md5 hex of the bytes sent, size) and the completed object's ETag must be
md5(concat(part md5s))-N, which proves the object is exactly these parts in part-number order."""
import hashlib, json, os, subprocess, time

S3 = "/home/user/workspace/.amp/in/orb-backup/s3.sh"
env_fb = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/.config/bexar/filebase.env")) if "=" in l)
BUCKET = env_fb["FILEBASE_BUCKET"]


def api(*args, retries=6):
    delay = 10
    for attempt in range(retries):
        p = subprocess.run([S3, "s3api", *args, "--output", "json"], capture_output=True, text=True)
        if p.returncode == 0:
            return json.loads(p.stdout) if p.stdout.strip() else {}
        if attempt == retries - 1:
            raise RuntimeError(f"s3api {args[0]}: {p.stderr[-500:]}")
        time.sleep(delay); delay *= 2


def create(key, meta=None):
    return api("create-multipart-upload", "--bucket", BUCKET, "--key", key, *(["--metadata", meta] if meta else []))["UploadId"]


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while b := f.read(1 << 24):
            h.update(b)
    return h.hexdigest()


def upload_part(key, uid, n, path):
    md5 = md5_of(path)
    r = api("upload-part", "--bucket", BUCKET, "--key", key, "--upload-id", uid, "--part-number", str(n), "--body", path)
    et = r["ETag"].strip('"')
    if et != md5:
        raise RuntimeError(f"{key} part {n}: ETag {et} != md5 {md5}")
    return {"n": n, "etag": et, "size": os.path.getsize(path)}


def complete(key, uid, parts):
    parts = sorted(parts, key=lambda p: p["n"])
    if [p["n"] for p in parts] != list(range(1, len(parts) + 1)):
        raise RuntimeError(f"{key}: part numbers {[p['n'] for p in parts]}")
    doc = {"Parts": [{"PartNumber": p["n"], "ETag": '"' + p["etag"] + '"'} for p in parts]}
    r = api("complete-multipart-upload", "--bucket", BUCKET, "--key", key, "--upload-id", uid, "--multipart-upload", json.dumps(doc))
    want = hashlib.md5(b"".join(bytes.fromhex(p["etag"]) for p in parts)).hexdigest() + f"-{len(parts)}"
    got = r.get("ETag", "").strip('"')
    if got != want:
        raise RuntimeError(f"{key}: completed ETag {got} != {want}")
    return {"etag": got, "bytes": sum(p["size"] for p in parts), "parts": len(parts)}


def head(key):
    h = api("head-object", "--bucket", BUCKET, "--key", key)
    return {"bytes": h.get("ContentLength"), "etag": h.get("ETag", "").strip('"'), "metadata": {k.lower(): v for k, v in (h.get("Metadata") or {}).items()}}
