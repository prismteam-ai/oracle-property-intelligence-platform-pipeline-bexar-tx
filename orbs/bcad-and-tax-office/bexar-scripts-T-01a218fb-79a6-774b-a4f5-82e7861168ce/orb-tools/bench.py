import http.client, ssl, sys, time, re, threading, queue, statistics, collections

HOST = "bexar.acttax.com"
PATH = "/act_webdev/bexar/reports/jurisdictiondetail.jsp?can={}&ownerno=0"
cans = open(sys.argv[1]).read().split()
workers = int(sys.argv[2])
ctx = ssl.create_default_context()
q = queue.Queue()
for c in cans:
    q.put(c)
lat, counts, oldest, lock = [], collections.Counter(), collections.Counter(), threading.Lock()
stop = threading.Event()
row_re = re.compile(r"\b(20\d\d)\b")


def classify(can, status, body):
    if status == 429: return "429"
    if status == 403: return "403"
    if status >= 500: return "5xx"
    if status != 200: return f"http{status}"
    t = body.decode("utf-8", "replace")
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<script.*?</script>", " ", t)))
    if "An error has occurred" in t: return "errorpage"
    if "captcha" in t.lower() or "challenge" in t.lower() and "cf-" in t.lower(): return "challenge"
    if can not in t or "Year Market Value" not in t: return "empty"
    i = t.find("Year Market Value"); j = t.find("Roll Year", i)
    yrs = [int(y) for y in re.findall(r"(?<![$\d,.])(20\d\d) \$", t[i:j])]
    with lock:
        oldest[min(yrs) if yrs else None] += 1
    return "ok"


def worker():
    conn = None
    while not stop.is_set():
        try:
            can = q.get_nowait()
        except queue.Empty:
            return
        t0 = time.time()
        try:
            for attempt in (0, 1):
                if conn is None:
                    conn = http.client.HTTPSConnection(HOST, timeout=60, context=ctx)
                    with lock: counts["_new_conn"] += 1
                try:
                    conn.request("GET", PATH.format(can), headers={"User-Agent": "Mozilla/5.0", "Connection": "keep-alive"})
                    r = conn.getresponse(); body = r.read(); st = r.status
                    break
                except (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError):
                    conn.close(); conn = None
                    if attempt: raise
                    with lock: counts["_stale_retry"] += 1
            if r.getheader("connection", "").lower() == "close":
                conn.close(); conn = None
            kind = classify(can, st, body)
        except Exception as e:
            kind = "exc:" + type(e).__name__
            try: conn.close()
            except Exception: pass
            conn = None
        dt = time.time() - t0
        with lock:
            lat.append(dt); counts[kind] += 1
            refusals = sum(v for k, v in counts.items() if k in ("429", "403", "challenge"))
            okn = counts["ok"]
        if refusals >= 3:
            stop.set()  # back off: stop the run at the first sustained refusals
        elif kind != "ok":
            time.sleep(5)


start = time.time()
ts = [threading.Thread(target=worker) for _ in range(workers)]
[t.start() for t in ts]; [t.join() for t in ts]
el = time.time() - start
lat.sort()
n = len(lat)
print(f"workers={workers} n={n} elapsed={el:.1f}s rate={n/el*3600:.0f}/h "
      f"p50={lat[n//2]:.2f}s p95={lat[int(n*0.95)-1]:.2f}s max={lat[-1]:.2f}s counts={dict(counts)} "
      f"oldest_year={dict(oldest)} stopped_early={stop.is_set()}")
