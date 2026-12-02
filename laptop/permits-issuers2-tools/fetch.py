#!/usr/bin/env python3
"""Resumable GET capture with one receipt per file; stops on any refusal/challenge.
usage: python3 -I fetch.py <out_dir> <urls.tsv>   (tsv: url<TAB>filename ; '#' lines ignored)
env: GAP_S (seconds between requests, default 2), MAX (max files this run)
Exit 0 done, 3 stopped on block (see <out_dir>/_STOPPED.json)."""
import sys, os, json, time, hashlib, urllib.request, urllib.error, datetime
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
MARKERS = (b'Just a moment', b'cf-chl', b'g-recaptcha', b'h-captcha', b'cf-turnstile', b'Performing security verification', b'Attention Required')
out, lst = sys.argv[1], sys.argv[2]
gap = float(os.environ.get('GAP_S', '2')); mx = int(os.environ.get('MAX', '0') or 0)
os.makedirs(out, exist_ok=True)
rows = [l.rstrip('\n').split('\t') for l in open(lst) if l.strip() and not l.startswith('#')]
done = n = 0; t0 = time.time()
def stop(reason, url, status):
    json.dump({'reason': reason, 'url': url, 'http_status': status, 'at': datetime.datetime.now(datetime.timezone.utc).isoformat()}, open(os.path.join(out, '_STOPPED.json'), 'w'), indent=1)
    print('STOPPED', reason, status, url, file=sys.stderr); sys.exit(3)
for url, name in rows:
    path = os.path.join(out, name); rec = path + '.receipt.json'
    if os.path.exists(path) and os.path.exists(rec): done += 1; continue
    if mx and n >= mx: break
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.9'})
    s = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as r: body = r.read(); status = r.status; ctype = r.headers.get('content-type'); final = r.geturl()
    except urllib.error.HTTPError as e:
        b = e.read()[:4000]
        if e.code == 404:
            json.dump({'source_http_request': {'method': 'GET', 'url': url}, 'http_status': 404, 'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}, open(path + '.404.json', 'w')); n += 1; time.sleep(gap); continue
        stop('challenge' if any(m in b for m in MARKERS) else f'http_{e.code}', url, e.code)
    except Exception as e:
        stop(f'error:{type(e).__name__}:{e}', url, None)
    if any(m in body[:20000] for m in MARKERS) and b'%PDF' not in body[:8]: stop('challenge_in_200', url, status)
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    open(path, 'wb').write(body)
    json.dump({'source_http_request': {'method': 'GET', 'url': url}, 'final_url': final, 'http_status': status, 'content_type': ctype, 'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest(), 'elapsed_s': round(time.time() - s, 3), 'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}, open(rec, 'w'), indent=1)
    n += 1; done += 1; time.sleep(gap)
print(json.dumps({'fetched_this_run': n, 'complete': done, 'total': len(rows), 'wall_s': round(time.time() - t0, 1)}))
