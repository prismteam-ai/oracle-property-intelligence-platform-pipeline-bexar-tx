# Fetch a page (plain HTTPS, profile UA) and print links whose text/href mention permit reports or lists. Read-only probe.
#   python3 -I city-scan.py <url> [regex]
import sys, re, html, urllib.request, time
url = sys.argv[1]; rx = re.compile(sys.argv[2] if len(sys.argv) > 2 else r'report|issued|monthly|log|list|activity|search|portal|record', re.I)
t0 = time.time()
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36", "Accept-Language": "en-US,en;q=0.9"})
try:
    with urllib.request.urlopen(req, timeout=30) as r: st, body = r.status, r.read().decode("utf-8", "replace")
except Exception as e:
    print(url, "ERR", e); sys.exit(0)
print(url, st, f"{time.time()-t0:.2f}s", len(body))
seen = set()
for h, a in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', body, flags=re.S | re.I):
    a = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', a))).strip()
    if (rx.search(a) or rx.search(h)) and re.search(r'permit|build|develop|inspect|report|portal|record|code', a + h, re.I) and h not in seen:
        seen.add(h); print("  ", h[:140], "|", a[:70])
