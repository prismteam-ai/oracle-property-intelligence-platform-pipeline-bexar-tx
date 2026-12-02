"""Harvest Lytle, TX CivicGov 4.0 public permit list and permit pages.

One worker, 1-2 s pacing. Raw HTML saved under raw/, one receipt per request in receipts.jsonl.
Resumable: skips URLs whose raw file already exists with HTTP 200.
"""
import hashlib, json, os, random, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

BASE = "https://www.civicgov4.com/tx_lytle/portal/index.php"
OUT = sys.argv[1]
RAW = os.path.join(OUT, "raw")
os.makedirs(os.path.join(RAW, "list"), exist_ok=True)
os.makedirs(os.path.join(RAW, "view"), exist_ok=True)
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
receipts = open(os.path.join(OUT, "receipts.jsonl"), "a")


def fetch(url, path):
    if os.path.exists(path):
        return open(path, encoding="utf-8", errors="replace").read()
    for attempt in range(4):
        time.sleep(random.uniform(1.0, 2.0))
        ts = datetime.now(timezone.utc).isoformat()
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60)
            status, body = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, body = e.code, e.read()
        except Exception as e:  # network error: back off and retry
            print("ERR", url, e, flush=True)
            time.sleep(10 * (attempt + 1))
            continue
        receipts.write(json.dumps({"url": url, "method": "GET", "fetched_at": ts, "status": status,
                                   "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                                   "file": os.path.relpath(path, OUT)}) + "\n")
        receipts.flush()
        if status == 429 or status >= 500:
            time.sleep(30 * (attempt + 1))
            continue
        text = body.decode("utf-8", errors="replace")
        if status == 200:
            open(path, "w", encoding="utf-8").write(text)
        return text
    return ""


first = fetch(f"{BASE}?r=permits/admin&Permits_page=1", os.path.join(RAW, "list", "page-0001.html"))
last = max(int(x) for x in re.findall(r"Permits_page=(\d+)", first))
total = re.search(r"of (\d+) results", first).group(1)
print("list pages", last, "results", total, flush=True)
ids = []
for p in range(1, last + 1):
    html = fetch(f"{BASE}?r=permits/admin&Permits_page={p}", os.path.join(RAW, "list", f"page-{p:04d}.html"))
    for i in re.findall(r"r=permits/view&amp;id=(\d+)", html):
        if i not in ids:
            ids.append(i)
print("ids", len(ids), flush=True)
for n, i in enumerate(ids, 1):
    fetch(f"{BASE}?r=permits/view&id={i}", os.path.join(RAW, "view", f"{int(i):06d}.html"))
    if n % 100 == 0:
        print("views", n, flush=True)
print("DONE", len(ids), flush=True)
