"""Read-only probe: Converse SmartGov advanced search result count per IssuedOn range (page 0 only), one worker, 6 s apart.
Same request shape as converse/x/data/harvest.py. usage: converse_yearcount.py <out dir> <from:to>..."""
import hashlib, http.cookiejar, json, os, random, re, string, sys, time, urllib.parse, urllib.request
HOST = "https://ci-converse-tx.smartgovcommunity.com"; ADV = HOST + "/ApplicationPublic/ApplicationSearchAdvanced"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def val():
    r = lambda: random.choice(string.ascii_lowercase); v = r() + str(int(time.time()) * 1000) + r(); p = random.randrange(10)
    return v[:p] + r() + r() + r() + v[p:]
def get(url, params=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode() if params else None,
                                 headers={"User-Agent": UA, "Referer": ADV + "?_conv=1"})
    b = op.open(req, timeout=60).read(); time.sleep(6); return b
get(ADV + "?_conv=1")
for rg in sys.argv[2:]:
    a, b = rg.split(":")
    page = get(ADV + "/Search", {"_conv": "1", "Module": "Permitting", "IssuedOn": f"{a} To {b}", "_applicationSearchPage": "0",
                                 "__submitFormValidator__": val()})
    s = page.decode("utf-8", "replace")
    m = re.search(r"([\d,]+) results?<", s)
    n = 0 if "No results found" in s else (int(m.group(1).replace(",", "")) if m else None)
    rec = {"IssuedOn": f"{a} To {b}", "results": n, "sha256": hashlib.sha256(page).hexdigest(), "bytes": len(page)}
    open(f"{OUT}/counts.jsonl", "a").write(json.dumps(rec) + "\n"); print(json.dumps(rec), flush=True)
