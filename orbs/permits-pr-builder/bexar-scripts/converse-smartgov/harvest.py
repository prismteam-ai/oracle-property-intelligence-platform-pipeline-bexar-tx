"""Converse TX SmartGov harvester: portal advanced search, one IssuedOn day per query.

One worker, GAP seconds between requests, stops on any non-200 or unexpected page.
Raw responses go to OUT/raw/, one receipt per request to OUT/receipts.jsonl.
Resumable: days already finished are listed in OUT/days-done.txt.
"""
import datetime, hashlib, http.cookiejar, json, os, random, re, string, sys, time, urllib.parse, urllib.request

HOST = "https://ci-converse-tx.smartgovcommunity.com"
ADV = HOST + "/ApplicationPublic/ApplicationSearchAdvanced"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
OUT = sys.argv[1]
START = datetime.date.fromisoformat(os.environ.get("START", "2025-09-09"))
END = datetime.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else datetime.date.today()
GAP = float(os.environ.get("GAP", "4"))
NEWEST_FIRST = os.environ.get("ORDER") == "newest"

os.makedirs(OUT + "/raw", exist_ok=True)
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
last = [0.0]


def validator():
    # Same shape as FormSupport.requestVerificationString in the portal's own JS.
    r = lambda: random.choice(string.ascii_lowercase)
    val = r() + str(int(time.time()) * 1000) + r()
    p = random.randrange(10)
    return val[:p] + r() + r() + r() + val[p:]


def fetch(url, params, name):
    wait = GAP + random.uniform(0, 1) - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    body = urllib.parse.urlencode(params).encode() if params is not None else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Referer": ADV + "?_conv=1"})
    captured = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with opener.open(req, timeout=60) as resp:
            status, data = resp.status, resp.read()
    except urllib.error.HTTPError as e:
        status, data = e.code, e.read()
    last[0] = time.time()
    path = f"raw/{name}.html"
    with open(f"{OUT}/{path}", "wb") as f:
        f.write(data)
    rec = {"url": url, "method": "POST" if body else "GET", "params": params, "captured_at": captured,
           "http_status": status, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "file": path}
    with open(OUT + "/receipts.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    if status != 200:
        sys.exit(f"BLOCK: HTTP {status} on {name}")
    return data.decode("utf-8", "replace")


def result_count(page, name):
    if "No results found" in page:
        return 0
    m = re.search(r"([\d,]+) results?<", page)
    if not m:
        sys.exit(f"BLOCK: unexpected page {name}")
    return int(m.group(1).replace(",", ""))


done_path = OUT + "/days-done.txt"
done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()
fetch(ADV + "?_conv=1", None, "advanced-form")  # session cookie, like opening the page
step = datetime.timedelta(days=-1 if NEWEST_FIRST else 1)
day = END if NEWEST_FIRST else START
while START <= day <= END:
    key = day.isoformat()
    if key not in done:
        d = day.strftime("%m/%d/%Y")
        base = {"_conv": "1", "Module": "Permitting", "IssuedOn": f"{d} To {d}"}
        page = fetch(ADV + "/Search", {**base, "_applicationSearchPage": "0", "__submitFormValidator__": validator()}, f"{key}-p0")
        n = result_count(page, key)
        got = page.count("search-result-item")
        for p in range(1, (n + 9) // 10):
            pg = fetch(ADV + "/SearchPage", {**base, "_applicationSearchPage": str(p), "__submitFormValidator__": validator()}, f"{key}-p{p}")
            if result_count(pg, f"{key}-p{p}") != n:
                sys.exit(f"BLOCK: result count changed on {key} page {p}")
            got += pg.count("search-result-item")
        if got != n:
            sys.exit(f"BLOCK: {key} expected {n} items, got {got}")
        with open(done_path, "a") as f:
            f.write(key + "\n")
        print(key, n, flush=True)
    day += step
print("DONE", flush=True)
