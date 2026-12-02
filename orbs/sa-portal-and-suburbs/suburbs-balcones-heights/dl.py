"""Polite sequential downloader. args: links.json outdir yearfilter(comma) [--only substr]"""
import sys, json, re, time, hashlib, os, datetime, urllib.request, urllib.error
from urllib.parse import quote, urlsplit, urlunsplit, unquote

links = json.load(open(sys.argv[1]))
out = sys.argv[2]
years = sys.argv[3].split(',')
os.makedirs(out, exist_ok=True)

def norm(u):
    s = urlsplit(u)
    # resolve dot segments, re-quote path
    parts = []
    for seg in unquote(s.path).split('/'):
        if seg == '..':
            parts and parts.pop()
        elif seg != '.':
            parts.append(seg)
    return urlunsplit((s.scheme, s.netloc, quote('/'.join(parts)), '', ''))

def date_of(x):
    m = re.search(r'(\d{2})/(\d{2})/(\d{2})', x['ctx'])
    if m:
        return f"20{m.group(3)}-{m.group(1)}-{m.group(2)}"
    return None

seen = set(); todo = []
for x in links:
    if 'packet' not in (x['url'] + x['text']).lower() or not x['page'].startswith(('2024-2025', '2026-2027')):
        continue
    u = norm(x['url'])
    if u in seen: continue
    seen.add(u)
    d = date_of(x) or 'unknown'
    todo.append((u, d, x))

for u, d, x in todo:
    yr = d[:4]
    if yr not in years and d != 'unknown': continue
    base = re.sub(r'[^A-Za-z0-9.]+', '_', unquote(u.rsplit('/', 1)[1]))
    fn = f"bhtx_cc_{d}_{base}"
    path = os.path.join(out, fn)
    if os.path.exists(path + '.receipt.json'):
        print('skip', fn); continue
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (public-records research)'})
    try:
        r = urllib.request.urlopen(req, timeout=120)
        status = r.status; data = r.read(); final = r.geturl(); ctype = r.headers.get('Content-Type', '')
    except urllib.error.HTTPError as e:
        print('HTTP', e.code, u)
        if e.code in (403, 429): sys.exit('STOP: ' + str(e.code))
        time.sleep(2); continue
    if not data.startswith(b'%PDF'):
        print('NOT PDF (possible challenge)', u, ctype, data[:200]); sys.exit('STOP: non-pdf')
    open(path, 'wb').write(data)
    rec = {'url': u, 'final_url': final,
           'captured_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'http_status': status, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
           'egress': 'gcp-oregon-direct', 'meeting_date': d, 'listing_page': x['page'].replace('.html', ''),
           'listing_context': ' '.join(x['ctx'].split())}
    json.dump(rec, open(path + '.receipt.json', 'w'), indent=1)
    print(status, len(data), fn, flush=True)
    time.sleep(2)
