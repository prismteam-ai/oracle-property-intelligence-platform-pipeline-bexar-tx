"""Polite cached fetcher with receipts (one worker, >=3 s between network requests).

usage: python3 -I fetch.py URL [URL...]   -> prints cache path per URL
Receipts append to receipts.jsonl: url, time (UTC), HTTP status, sha256, bytes, path.
"""
import hashlib, json, os, sys, time, urllib.request, urllib.error, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = '/tmp/unt-cache'
RECEIPTS = os.path.join(HERE, 'receipts.jsonl')
STAMP = '/tmp/unt-cache/.last'
UA = 'Mozilla/5.0 (Bexar County permit research; polite, 1 req/3s)'


def path_for(url):
    return os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest()[:20] + os.path.splitext(url.split('?')[0].rstrip('/'))[1][:5])


def get(url):
    os.makedirs(CACHE, exist_ok=True)
    p = path_for(url)
    if os.path.exists(p):
        return p, open(p, 'rb').read()
    try:
        wait = 3.2 - (time.time() - os.path.getmtime(STAMP))
        if wait > 0:
            time.sleep(wait)
    except FileNotFoundError:
        pass
    status, body = None, b''
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60) as r:
                status, body = r.status, r.read()
            break
        except urllib.error.HTTPError as e:
            status, body = e.code, e.read()
            if e.code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:  # network
            status, body = f'ERR {e}', b''
        open(STAMP, 'w').close()
        time.sleep(15 * (attempt + 1))
    open(STAMP, 'w').close()
    rec = dict(url=url, time=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), status=status,
               sha256=hashlib.sha256(body).hexdigest(), bytes=len(body), path=p)
    with open(RECEIPTS, 'a') as f:
        f.write(json.dumps(rec) + '\n')
    if status == 200:
        open(p, 'wb').write(body)
        return p, body
    return None, body


if __name__ == '__main__':
    for u in sys.argv[1:]:
        print(get(u)[0])
