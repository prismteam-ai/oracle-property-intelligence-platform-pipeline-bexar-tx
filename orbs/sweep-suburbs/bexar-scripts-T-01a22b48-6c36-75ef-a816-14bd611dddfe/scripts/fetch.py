"""Fetch URLs with receipts. Usage: fetch.py <urls.txt> <outdir> [workers=2] [delay=1.0]
Writes <outdir>/receipts.jsonl: url, fetched_at_utc, status, bytes, sha256, file, content_type."""
import sys, os, json, hashlib, time, re, threading, datetime, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import requests

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
urls_file, outdir = sys.argv[1], sys.argv[2]
workers = int(sys.argv[3]) if len(sys.argv) > 3 else 2
delay = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
os.makedirs(outdir, exist_ok=True)
rec_path = os.path.join(outdir, "receipts.jsonl")
done = set()
if os.path.exists(rec_path):
    for l in open(rec_path):
        r = json.loads(l)
        if r["status"] == 200:
            done.add(r["url"])
lock = threading.Lock()


def fname(u):
    h = hashlib.sha1(u.encode()).hexdigest()[:10]
    base = urllib.parse.unquote(urllib.parse.urlparse(u).path.rsplit("/", 1)[-1]) or "index"
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base)[-80:]
    return f"{h}_{base}"


def get(u):
    if u in done:
        return
    s = requests.Session()
    s.headers["User-Agent"] = UA
    for attempt in range(4):
        try:
            r = s.get(u, timeout=120)
            status, body, ct = r.status_code, r.content, r.headers.get("content-type", "")
        except Exception as e:
            status, body, ct = 0, b"", str(e)[:200]
        if status in (429, 500, 502, 503, 504, 0):
            time.sleep(5 * (attempt + 1))
            continue
        break
    f = fname(u)
    if status == 200:
        open(os.path.join(outdir, f), "wb").write(body)
    rec = dict(url=u, fetched_at_utc=datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
               status=status, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
               file=f if status == 200 else None, content_type=ct)
    with lock:
        open(rec_path, "a").write(json.dumps(rec) + "\n")
    print(status, len(body), u[-90:], flush=True)
    time.sleep(delay)


urls = [l.strip() for l in open(urls_file) if l.strip()]
with ThreadPoolExecutor(workers) as ex:
    list(ex.map(get, urls))
