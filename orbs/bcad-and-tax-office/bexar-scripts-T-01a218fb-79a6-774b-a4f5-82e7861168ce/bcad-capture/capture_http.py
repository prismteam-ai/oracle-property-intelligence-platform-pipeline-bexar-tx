"""BCAD HGO capture with one long-lived HTTP client (keep-alive) instead of a CLI process per flow.

Same requests, same order and same output as `capture.py` (Elephant CLI 2 `prepare`):
  * probe: detail Year=<current> + deed history (2027 when the account has no 2026 roll);
  * rest:  detail for the other 2021-2026 years in the probe's RollHistory, fetched once;
    a year answered with 204 is retried once and then recorded as years_unavailable;
  * a flow stops at its first non-2xx answer, as `prepare` does;
  * the capture ZIP holds the seed files byte for byte, then <id>.json with
    {"detail_<y>": {"source_http_request": {method, url, multiValueQueryString}, "response": ...},
     ..., "deeds": {...}} written by json.dumps(indent=2), exactly as capture.py writes it;
  * receipts keep capture.py's fields (flows with exit 0/2 and seconds, calls, years, ...).

What changes is transport: each worker thread keeps one HTTPS connection open (gzip
accepted), so a call no longer pays a process start and a TLS handshake. Per-call latency
(p50/p95), HTTP 429/403, resets and empty answers are counted in progress.json, not in the
receipts.

Run control (full mode):
  * workers: --workers N (e.g. 64); --steps 64,48,32: 3 refusals within 10 min step down to
    the next count (refusal = 429, 403, connection reset/refused, or an empty answer to a
    probe). Each step down backs off 30 s, doubling to 10 min.
  * failover: refusals that persist through back-off for --block-minutes (10) at the
    lowest step switch the whole run to the first spare exit that passes the check
    (am.i.mullvad.net through it, distinct address), at --spare-workers (8, the count
    measured for a proxy exit). Every 30 min one probe request is tried on the direct
    tunnel; on success the run moves back. Each switch is logged in backoff.jsonl.
    Spares are local HTTP CONNECT bridges to Mullvad SOCKS5 relays (socks_bridge.py),
    given as --spare name=127.0.0.1:port.
  * SIGTERM/SIGINT or --duration: stop taking accounts, finish in-flight ones, exit.

Usage
  capture_http.py accounts <ids.txt> <accounts.csv> <out-dir> [--workers N]   # recapture listed
                                                                              # accounts (account-list seeds)
  capture_http.py pilot <seed.csv> <props-dir> <out-dir> [--workers N]        # published seeds
  capture_http.py full <accounts.csv> <out-dir> [--workers 64] [--steps 64,48,32]
                       [--spare mkc=127.0.0.1:18081 ...] [--spare-workers 8] [--duration S]
"""
import argparse, collections, csv, gzip, hashlib, http.client, json, os, queue, re, signal, socket, ssl
import sys, threading, time, urllib.parse, zipfile, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capture import (B, DEEDS, YEARS, Empty, Transient, account_seed, detail, detail_ok)  # noqa: E402

HOST = "hgo.harrisgovern.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
WINDOW = 600


class Stats:
    """Per-call latency and answer counters for progress.json."""

    def __init__(self):
        self.lock = threading.Lock()
        self.calls = collections.deque()  # (time, seconds)
        self.status = collections.Counter()

    def add(self, secs, status):
        with self.lock:
            now = time.time()
            self.calls.append((now, secs))
            while self.calls and self.calls[0][0] < now - 900:
                self.calls.popleft()
            self.status[status] += 1

    def counts(self):
        with self.lock:
            return collections.Counter(self.status)

    def snapshot(self, window=900):
        with self.lock:
            now = time.time()
            xs = sorted(s for t, s in self.calls if t > now - window)
        pct = lambda q: round(xs[min(len(xs) - 1, int(q * len(xs)))], 3) if xs else None
        return {"calls_15min": len(xs), "p50_s": pct(0.5), "p95_s": pct(0.95),
                "mean_s": round(sum(xs) / len(xs), 3) if xs else None, "answers": dict(self.status)}


STATS = Stats()
STATS_BY = collections.defaultdict(Stats)  # per exit label


def stat(label, secs, status):
    STATS.add(secs, status)
    STATS_BY[label].add(secs, status)


class Client:
    """One keep-alive HTTPS connection to HGO, direct or through a local CONNECT bridge."""

    def __init__(self, route, label=None):
        self.route = route  # None = direct, "127.0.0.1:port" = bridge
        self.label = label or ("direct" if route is None else route)
        self.conn = None
        self.siblings = []  # extra connections for --parallel-years

    def _connect(self):
        ctx = ssl.create_default_context()
        if self.route:
            h, p = self.route.split(":")
            c = http.client.HTTPSConnection(h, int(p), timeout=60, context=ctx)
            c.set_tunnel(HOST, 443)
        else:
            c = http.client.HTTPSConnection(HOST, 443, timeout=60, context=ctx)
        return c

    def close(self):
        for c in getattr(self, "siblings", []):
            c.close()
        if self.conn:
            try:
                self.conn.close()
            except Exception:
                pass
        self.conn = None

    def get(self, url, mvqs):
        """GET url?mvqs. Returns (status, body bytes, seconds). Raises Transient on transport errors."""
        path = urllib.parse.urlsplit(url).path + "?" + urllib.parse.urlencode(
            [(k, v) for k, vs in mvqs.items() for v in vs])
        headers = {"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "gzip"}
        for attempt in (1, 2):
            reused = self.conn is not None
            if not self.conn:
                self.conn = self._connect()
            t = time.time()
            try:
                self.conn.request("GET", path, headers=headers)
                r = self.conn.getresponse()
                body = r.read()
                secs = time.time() - t
                if r.getheader("Content-Encoding", "").lower() == "gzip":
                    body = gzip.decompress(body)
                if r.getheader("Connection", "").lower() == "close" or r.will_close:
                    self.close()
                stat(self.label, secs, r.status)
                return r.status, body, secs
            except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError,
                    http.client.BadStatusLine, http.client.CannotSendRequest, http.client.ResponseNotReady) as e:
                self.close()
                if reused and attempt == 1:
                    continue  # the server closed an idle keep-alive connection: not a refusal
                stat(self.label, time.time() - t, "reset")
                raise Transient(f"Connection reset: {type(e).__name__} for https://{HOST}{path}")
            except (socket.timeout, TimeoutError) as e:
                self.close()
                stat(self.label, time.time() - t, "timeout")
                raise Transient(f"timeout for https://{HOST}{path}")
            except (ConnectionRefusedError, OSError, ssl.SSLError) as e:
                self.close()
                stat(self.label, time.time() - t, "refused" if isinstance(e, ConnectionRefusedError) else "neterror")
                raise Transient(f"{'Connection refused' if isinstance(e, ConnectionRefusedError) else 'network error'}: "
                                f"{type(e).__name__} {e} for https://{HOST}{path}")
            except Exception as e:  # e.g. AttributeError from http.client when a connection dies mid-read
                self.close()
                stat(self.label, time.time() - t, "reset")
                raise Transient(f"Connection reset: {type(e).__name__} {e} for https://{HOST}{path}")


class H2Client:
    """HTTP/2 transport: one shared httpx client multiplexes every worker's requests over one
    connection (BCAD offers h2). Same interface and error classes as Client. Direct route only;
    a failover to a spare exit uses Client (HTTP/1.1 through the bridge)."""
    shared = None
    lock = threading.Lock()

    def __init__(self, route=None):
        import httpx
        self.httpx = httpx
        with H2Client.lock:
            if H2Client.shared is None:
                H2Client.shared = httpx.Client(http2=True, timeout=60, headers={"User-Agent": UA, "Accept": "application/json",
                                                                               "Accept-Encoding": "gzip"},
                                               limits=httpx.Limits(max_connections=4, max_keepalive_connections=4))
        self.c = H2Client.shared

    def close(self):
        pass

    def get(self, url, mvqs):
        params = [(k, v) for k, vs in mvqs.items() for v in vs]
        t = time.time()
        try:
            r = self.c.get(url, params=params)
            secs = time.time() - t
            stat("direct-h2", secs, r.status_code)
            return r.status_code, r.content, secs
        except self.httpx.TimeoutException:
            stat("direct-h2", time.time() - t, "timeout")
            raise Transient(f"timeout for {url}")
        except (self.httpx.RemoteProtocolError, self.httpx.ReadError, self.httpx.WriteError) as e:
            stat("direct-h2", time.time() - t, "reset")
            raise Transient(f"Connection reset: {type(e).__name__} for {url}")
        except self.httpx.ConnectError as e:
            stat("direct-h2", time.time() - t, "refused")
            raise Transient(f"Connection refused: {e} for {url}")


TRANSPORT = "h1"


def make_client(route):
    return H2Client() if TRANSPORT == "h2" and route is None else Client(route)


def _num(s):
    """Parse a JSON float the way Elephant CLI 2 writes it back: an integral value becomes an
    integer (100.0000000000 -> 100), so <id>.json is byte-identical to a `prepare` capture."""
    f = float(s)
    return int(f) if f.is_integer() and abs(f) < 2 ** 53 else f


def run_flow(client, rid, flow):
    """Fetch a flow's requests in order, stopping at the first non-2xx like `prepare`.
    Returns (exit_code, seconds, message, doc); exit 0 = every request answered 2xx."""
    doc, t0 = {}, time.time()
    for item in flow:
        req = item["request"]
        mvqs = {k: [v.replace("{{=it.request_identifier}}", rid) for v in vs] for k, vs in req["multiValueQueryString"].items()}
        status, body, _ = client.get(req["url"], mvqs)
        if status == 429 or status == 403:
            raise Transient(f"HTTP {status} {'Too Many Requests' if status == 429 else 'Forbidden'} for {req['url']}")
        if status in (502, 503, 504):
            raise Transient(f"HTTP error {status} for {req['url']}")
        if status >= 400:
            return 2, round(time.time() - t0, 2), f"error: Prepare failed: HTTP error {status}", doc
        if body.strip():
            try:
                response = json.loads(body, parse_float=_num)
            except ValueError:
                raise Empty(f"{item['key']}: 2xx with a body that is not JSON")
        else:
            response = None  # 204: readiness rejects it, as with prepare's output
        doc[item["key"]] = {"source_http_request": {"method": req["method"], "url": req["url"],
                                                    "multiValueQueryString": mvqs}, "response": response}
    return 0, round(time.time() - t0, 2), "", doc


PARALLEL_YEARS = False
_POOL = None


def run_flow_parallel(client, rid, flow):
    """Same requests and result as run_flow, but sent at the same time, each on its own
    keep-alive connection of this worker (client + siblings). Every request is sent."""
    global _POOL
    import concurrent.futures as cf
    if _POOL is None:
        _POOL = cf.ThreadPoolExecutor(512)
    while len(client.siblings) < len(flow) - 1:
        client.siblings.append(Client(client.route, client.label))
    conns = [client] + client.siblings
    t0 = time.time()

    def one(i):
        return run_flow(conns[i], rid, [flow[i]])

    futs = [_POOL.submit(one, i) for i in range(len(flow))]
    results = []
    for f in futs:
        results.append(f.result())  # Transient propagates (429/403/5xx/reset/timeout), as in run_flow
    doc = {}
    for code, _, msg, d in results:
        if code != 0:
            return code, round(time.time() - t0, 2), msg, doc
        doc.update(d)
    return 0, round(time.time() - t0, 2), "", doc


# Capture mode. "full": detail for every roll year (the layout of capture.py). "light": the
# current-year detail (with RollHistory) and the deed history as before, and for the other
# roll years 2021-2025 property-taxing-jurisdiction-and-rate (~4 KB instead of 12-15 KB).
# The light call returns the detail's TaxingJurisdictions rows (per-unit taxable value, rate,
# freeze) but no values block and no exemption codes; the transform takes those years'
# values from RollHistory. Every receipt names its mode.
MODE = "full"
LIGHT_YEARS = range(2021, 2026)


def rate(y):
    return {"key": f"rate_{y}", "request": {"method": "GET", "url": B + "property-taxing-jurisdiction-and-rate",
            "multiValueQueryString": {"PropertyId": ["{{=it.request_identifier}}"], "Year": [str(y)]}}}


def rate_ok(doc, rid, y):
    r = (doc.get(f"rate_{y}") or {}).get("response")
    return isinstance(r, list) and bool(r) and all(str(x.get("prop_id")) == rid and int(x.get("sup_yr") or 0) == y for x in r)


def year_item(y):
    return rate(y) if MODE == "light" and y in LIGHT_YEARS else detail(y)


def year_ok(doc, rid, y):
    return rate_ok(doc, rid, y) if MODE == "light" and y in LIGHT_YEARS else detail_ok(doc, rid, y)


def capture_account(client, rid, seed_files, final, first_year=2026):
    """Same algorithm and output as capture.capture_account, over a kept-alive client."""
    rec = {"request_identifier": rid, "calls": 0, "flows": [], "mode": MODE}
    try:
        return _capture(client, rec, rid, seed_files, final, first_year)
    except Transient as e:
        e.calls = rec["calls"] + 1
        raise


def _capture(client, rec, rid, seed_files, final, first_year):
    current, doc = None, None
    for y in ([2026, 2027] if first_year == 2026 else [2027]):
        code, secs, msg, d = run_flow(client, rid, [detail(y), DEEDS])
        if code != 0:
            rec["calls"] += 1
            rec["flows"].append({"flow": f"probe_{y}", "exit": code, "seconds": secs, "error": msg})
            continue
        rec["calls"] += 2
        rec["flows"].append({"flow": f"probe_{y}", "exit": 0, "seconds": secs})
        if not detail_ok(d, rid, y) or not isinstance(d["deeds"].get("response"), list):
            raise Empty(f"probe_{y}: 2xx without a usable detail body (HTTP 204?)")
        current, doc = y, d
        break
    if current is None:
        rec["status"] = "no-roll (HTTP 500 for 2026 and 2027)"
        return rec
    hist = {h.get("Year") for h in doc[f"detail_{current}"]["response"]["RollHistory"]}
    rest_years = sorted(y for y in YEARS if y in hist and y != current)  # current year and deeds: not again
    merged = dict(doc)
    for attempt in (1, 2):
        if not rest_years:
            break
        flow = [year_item(y) for y in rest_years]
        code, secs, msg, more = (run_flow_parallel if PARALLEL_YEARS and len(flow) > 1 else run_flow)(client, rid, flow)
        rec["flows"].append({"flow": "rest" if attempt == 1 else "rest_retry", "years": rest_years, "exit": code,
                             "seconds": secs, **({"error": msg} if code else {})})
        if code != 0:
            rec["calls"] += len(rest_years) if PARALLEL_YEARS else len(more) + 1
            raise Transient(f"rest flow failed: {msg}")
        rec["calls"] += len(rest_years)
        good = [y for y in rest_years if year_ok(more, rid, y)]
        merged.update({year_item(y)["key"]: more[year_item(y)["key"]] for y in good})
        rest_years = [y for y in rest_years if y not in good]
        if rest_years and attempt == 1:
            time.sleep(5)
    keys = sorted((k for k in merged if k != "deeds"), key=lambda k: (int(k.rsplit("_", 1)[1]), k))
    years = [int(k.rsplit("_", 1)[1]) for k in keys]
    ordered = {k: merged[k] for k in keys}  # full mode: detail_<y> ascending, as capture.py writes
    ordered["deeds"] = merged["deeds"]
    if MODE == "light":
        rec["light_years"] = [int(k[5:]) for k in keys if k.startswith("rate_")]
    os.makedirs(os.path.dirname(final) or ".", exist_ok=True)
    tmp = f"{final}.{os.getpid()}.{threading.get_ident()}.tmp"  # never shared by two writers
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(seed_files):
            z.writestr(n, seed_files[n])
        z.writestr(f"{rid}.json", json.dumps(ordered, indent=2))
    os.replace(tmp, final)
    if rest_years:
        rec["years_unavailable"] = rest_years
    rec.update(status="captured", current_year=current, years=years, bytes=os.path.getsize(final),
               sha256=hashlib.sha256(open(final, "rb").read()).hexdigest())
    return rec


def seed_bytes(row):
    return {n: json.dumps(o).encode() for n, o in account_seed(row).items()}


# ------------------------------------------------------------------ small runs (identity checks)
def small(jobs, out, workers):
    """jobs: list of (rid, seed_files, first_year). Writes <out>/<rid>.zip and receipts.json."""
    os.makedirs(out, exist_ok=True)
    q = queue.Queue()
    for j in jobs:
        q.put(j)
    receipts, lock = [], threading.Lock()

    def worker():
        c = make_client(None)
        while True:
            try:
                rid, seeds, first = q.get_nowait()
            except queue.Empty:
                c.close()
                return
            for attempt in range(5):
                try:
                    rec = capture_account(c, rid, seeds, os.path.join(out, f"{rid}.zip"), first)
                    break
                except Transient as e:
                    rec = {"request_identifier": rid, "status": f"transient: {e}"}
                    time.sleep(10 * (attempt + 1))
            with lock:
                receipts.append(rec)

    t0 = time.time()
    ts = [threading.Thread(target=worker) for _ in range(workers)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    json.dump(sorted(receipts, key=lambda r: r["request_identifier"]), open(os.path.join(out, "receipts.json"), "w"), indent=1)
    print(json.dumps({"accounts": len(jobs), "wall_s": round(time.time() - t0, 1), "workers": workers,
                      "calls": sum(r.get("calls", 0) for r in receipts), "latency": STATS.snapshot()}))


# ------------------------------------------------------------------ full run
def bridge_exit_ip(route):
    """Exit address seen through a bridge, or None."""
    try:
        h, p = route.split(":")
        c = http.client.HTTPSConnection(h, int(p), timeout=20, context=ssl.create_default_context())
        c.set_tunnel("am.i.mullvad.net", 443)
        c.request("GET", "/json", headers={"User-Agent": UA})
        d = json.loads(c.getresponse().read())
        c.close()
        return d.get("ip") if d.get("mullvad_exit_ip") else None
    except Exception:
        return None


def lock_name(tag):
    return "capture-run.lock" if not tag else f"capture-run-{tag}.lock"


def take_lock(out, tag=""):
    """One capture per data directory and tag: the main run holds capture-run.lock (capture.py
    takes the same one), a tagged run (e.g. gap) holds capture-run-<tag>.lock."""
    import fcntl
    fh = open(os.path.join(out, lock_name(tag)), "a+")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"another capture holds {out}/{lock_name(tag)}; not starting")
    fh.seek(0); fh.truncate(); fh.write(str(os.getpid())); fh.flush()
    return fh


MAX_THREADS = 160
ERROR_ANSWERS = ("502", "503", "504", "429", "403", "reset", "refused", "timeout", "neterror")


class SharedAppend:
    """Append whole lines to a file shared by two processes (flock-serialized), optionally
    mirrored to a private file. Same write()/flush() interface as a file object."""

    def __init__(self, path, mirror=None):
        self.path, self.lockpath = path, path + ".lock"
        self.mirror = open(mirror, "a") if mirror else None
        self.buf = ""

    def write(self, text):
        self.buf += text

    def flush(self):
        import fcntl
        if not self.buf:
            return
        data, self.buf = self.buf, ""
        with open(self.lockpath, "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
                try:
                    os.write(fd, data.encode())
                finally:
                    os.close(fd)
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)
        if self.mirror:
            self.mirror.write(data)
            self.mirror.flush()


def lock_held(path):
    """True while another process holds an exclusive flock on path."""
    import fcntl
    if not os.path.exists(path):
        return False
    with open(path, "a+") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
            return False
        except OSError:
            return True


def full(accounts_csv, out, steps, spares, spare_workers, duration, block_minutes, stop_on_refusal=False, adaptive=None,
         also_exits=(), tag="", only=None, defer=None, yield_lock=None, home=("direct", None), defer_to=()):
    """adaptive: None, or dict(start, step, floor, cap, base_p50, window, hold) for the 5-minute controller.
    tag: a second run's name (files <name>-<tag>.*, own lock). only: capture just these ids.
    defer: these ids go to the end of the queue and, while yield_lock is held (the other run is
    alive), are left to that run. home: (name, route) this run normally uses; spares are its failover."""
    os.makedirs(os.path.join(out, "captures"), exist_ok=True)
    _lock = take_lock(out, tag)  # held until the process exits
    sfx = f"-{tag}" if tag else ""
    rows = list(csv.DictReader(open(accounts_csv)))
    if only is not None:
        rows = [r for r in rows if r["request_identifier"] in only]
    final = lambda rid: os.path.join(out, "captures", rid[-3:].rjust(3, "0"), f"{rid}.zip")
    todo = [r for r in rows if not os.path.exists(final(r["request_identifier"]))]
    # defer_to: [(ids, lockpath)]: shares owned by other runs. Queued last; skipped while that
    # run holds its lock; taken by this run if that run is gone (nothing is left behind).
    shares = list(defer_to) + ([(defer, yield_lock)] if defer else [])
    owner = {}
    for ids_, lk in shares:
        for i in ids_:
            owner.setdefault(i, lk)
    if owner:
        todo = [r for r in todo if r["request_identifier"] not in owner] + [r for r in todo if r["request_identifier"] in owner]
    q = queue.Queue()
    for r in todo:
        q.put(r)
    home_name, home_route = home
    skipped = collections.Counter()  # finished by the other run / left to the other run
    lock, t0 = threading.Lock(), time.time()
    st = {"total": len(rows), "done_before_start": len(rows) - len(todo), "done": 0, "failed": 0, "no_roll": 0,
          "calls": 0, "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "engine": "http-keepalive"}
    ctl = {"step": 0, "target": steps[0], "route": home_route, "route_name": home_name, "until": 0.0, "delay": 30,
           "refusals": [], "streak_start": None, "last_direct_try": 0.0, "switches": [], "stepdowns": []}
    stop = threading.Event()
    recent = collections.deque()
    # receipts.jsonl is shared by the main and the gap run (the conversion runner tails it):
    # every append is one whole line under an exclusive flock on receipts.jsonl.lock, so the two
    # runs never write it at the same moment. A tagged run also keeps receipts-<tag>.jsonl.
    receipts = SharedAppend(os.path.join(out, "receipts.jsonl"), os.path.join(out, f"receipts{sfx}.jsonl") if sfx else None)
    failed = open(os.path.join(out, f"failed{sfx}.jsonl"), "a")
    backoff = open(os.path.join(out, f"backoff{sfx}.jsonl"), "a")
    now_s = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def log(obj):
        with lock:
            backoff.write(json.dumps({"at": now_s(), **obj}) + "\n")
            backoff.flush()

    def pause():
        with lock:
            if time.time() >= ctl["until"]:
                ctl["until"] = time.time() + ctl["delay"]
                ctl["delay"] = min(ctl["delay"] * 2, 600)

    def switch(route, name, workers, why):
        with lock:
            ctl.update(route=route, route_name=name, target=workers, until=0.0, delay=30, refusals=[], streak_start=None,
                       last_refusal=None)
            ctl["switches"].append({"at": now_s(), "to": name, "workers": workers, "why": why})
        log({"exit": name, "switch": why, "workers": workers})

    def on_refusal(rid, e):
        now = time.time()
        if stop_on_refusal:
            log({"exit": ctl["route_name"], "stop": "first refusal (--stop-on-refusal)"})
            stop.set()
            return
        with lock:
            ctl["refusals"] = [t for t in ctl["refusals"] if t > now - WINDOW] + [now]
            # a refusal streak: refusals no more than 5 min apart; its length decides the failover
            if ctl.get("last_refusal") is None or now - ctl["last_refusal"] > 300:
                ctl["streak_start"] = now
            ctl["last_refusal"] = now
            n = len(ctl["refusals"])
            route_name, step = ctl["route_name"], ctl["step"]
        at_floor = (ctl["target"] <= adaptive["floor"]) if adaptive else (step + 1 >= len(steps))
        if n >= 3 and route_name == home_name and not adaptive and step + 1 < len(steps):
            with lock:
                ctl["step"] += 1
                ctl["target"] = steps[ctl["step"]]
                ctl["refusals"] = []
                ctl["stepdowns"].append({"at": now_s(), "to": ctl["target"]})
            log({"exit": route_name, "stepdown": f"3 refusals in 10 min: {ctl['target']} workers"})
        elif route_name == home_name and at_floor and ctl["streak_start"] and \
                now - ctl["streak_start"] > block_minutes * 60 and n >= 3:
            for name, route in spares:
                ip = bridge_exit_ip(route)
                if ip:
                    switch(route, name, spare_workers, f"{home_name} refused for {block_minutes}+ min; spare exit {ip}")
                    ctl["last_direct_try"] = time.time()
                    return
            log({"exit": home_name, "failover": "no spare exit passed the check"})

    def direct_ok():
        c = Client(home_route, home_name)
        try:
            code, _, _, d = run_flow(c, "348368", [detail(2026)])
            return code == 0 and detail_ok(d, "348368", 2026)
        except Transient:
            return False
        finally:
            c.close()

    def write_progress():
        now = time.time()
        with lock:
            while recent and recent[0] < now - 900:
                recent.popleft()
            window = min(900, now - t0)
            rate = len(recent) / window * 3600 if window > 60 else None
            finished = st["done_before_start"] + st["done"] + skipped["existing"]
            remaining = st["total"] - finished - st["failed"] - st["no_roll"]
            doc = {**st, "finished_total": finished, "remaining": remaining,
                   "workers": ctl["target"], "route": ctl["route_name"], "worker_steps": None if adaptive else steps,
                   "adaptive": ({**adaptive, "effective_cap": ctl.get("effective_cap"), "yielding": ctl.get("yielding"),
                                 "last_change": ctl.get("last_change"), "last_window": ctl.get("last_window"),
                                 "hold_until": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ctl["hold_until"]))
                                 if ctl.get("hold_until") else None, "changes": ctl.get("changes", [])[-20:]}
                                if adaptive else None),
                   "rate_per_hour_15min": int(rate) if rate else None,
                   "rate_per_hour_overall": int(st["done"] / (now - t0) * 3600) if now - t0 > 60 else None,
                   "calls_per_account": round(st["calls"] / max(1, st["done"] + st["failed"] + st["no_roll"]), 2), "mode": MODE, "transport": TRANSPORT,
                   "eta_hours": round(remaining / rate, 1) if rate else None,
                   "eta_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + remaining / rate * 3600)) if rate else None,
                   "refusals_10min": len([t for t in ctl["refusals"] if t > now - WINDOW]),
                   "paused": ctl["until"] > now, "stepdowns": ctl["stepdowns"], "switches": ctl["switches"],
                   "stopping": stop.is_set(), "updated_at": now_s(), "pid": os.getpid(),
                   "control": {"file": control_path, "pinned": bool(ctl.get("manual"))}}
        doc["latency"] = STATS.snapshot()
        comb = os.path.join(out, "progress-combined.json")
        if not tag and os.path.exists(comb):
            try:
                doc = {"bcad_total": json.load(open(comb)), **doc}  # all runs together (bcad_summary.py)
            except Exception:
                pass
        doc["parallel_years"] = PARALLEL_YEARS
        doc["exits"] = {k: v.snapshot() for k, v in list(STATS_BY.items())}
        doc.update(tag=tag or None, home=home_name, skipped_finished_by_other_run=skipped["existing"],
                   left_to_other_run=skipped["yielded"])
        tmp = os.path.join(out, f"progress{sfx}.json.{os.getpid()}.tmp")
        json.dump(doc, open(tmp, "w"), indent=1)
        os.replace(tmp, os.path.join(out, f"progress{sfx}.json"))

    def exit_worker(name, route):
        """--also-exit: a fixed egress next to direct; backs off on its own, never moves the direct controller."""
        client, own_until = Client(route, name), 0.0
        while not stop.is_set():
            if own_until > time.time():
                time.sleep(1)
                continue
            try:
                row = q.get_nowait()
            except queue.Empty:
                break
            rid = row["request_identifier"]
            if os.path.exists(final(rid)):
                skipped["existing"] += 1  # finished by the other run since the queue was built
                continue
            if rid in owner and owner[rid] and lock_held(owner[rid]):
                skipped["yielded"] += 1  # another run is alive and owns this account
                continue
            rec, extra = None, 0
            for attempt in range(5):
                try:
                    rec = capture_account(client, rid, seed_bytes(row), final(rid), 2027 if row["roll_years"] == "2027" else 2026)
                    break
                except Transient as e:
                    extra += getattr(e, "calls", 1)
                    rec = {"request_identifier": rid, "status": "failed", "kind": e.kind, "error": str(e)[-300:], "attempts": attempt + 1}
                    log({"exit": name, "account": rid, "kind": e.kind,
                         "refusal": e.kind == "empty" or bool(re.search(r"\b(429|403)\b|reset|refused", str(e), re.I)),
                         "error": str(e)[-200:]})
                    time.sleep(30 * (attempt + 1))
            rec["exit"], rec["at"] = name, round(time.time(), 1)
            with lock:
                st["calls"] += rec.get("calls", 0) + extra
                if rec["status"] == "captured":
                    st["done"] += 1
                    recent.append(time.time())
                    receipts.write(json.dumps(rec) + "\n")
                    receipts.flush()
                else:
                    st["no_roll" if rec["status"].startswith("no-roll") else "failed"] += 1
                    failed.write(json.dumps(rec) + "\n")
                    failed.flush()
        client.close()

    def worker(i):
        client, route = make_client(ctl["route"]), ctl["route"]
        while not stop.is_set():
            if i >= ctl["target"]:
                time.sleep(2)
                continue
            if ctl["until"] > time.time():
                time.sleep(min(5, ctl["until"] - time.time()))
                continue
            if route != ctl["route"]:
                client.close()
                client, route = make_client(ctl["route"]), ctl["route"]
            try:
                row = q.get_nowait()
            except queue.Empty:
                break
            rid = row["request_identifier"]
            if os.path.exists(final(rid)):
                skipped["existing"] += 1  # finished by the other run since the queue was built
                continue
            if rid in owner and owner[rid] and lock_held(owner[rid]):
                skipped["yielded"] += 1  # another run is alive and owns this account
                continue
            first = 2027 if row["roll_years"] == "2027" else 2026
            rec, extra, empties = None, 0, 0
            for attempt in range(5):
                while ctl["until"] > time.time() and not stop.is_set():
                    time.sleep(1)
                try:
                    rec = capture_account(client, rid, seed_bytes(row), final(rid), first)
                    break
                except Transient as e:
                    extra += getattr(e, "calls", 1)
                    msg = str(e)
                    is_ref = e.kind == "empty" or bool(re.search(r"\b(429|403)\b|reset|refused", msg, re.I))
                    rec = {"request_identifier": rid, "status": "failed", "kind": e.kind, "error": msg[-300:],
                           "attempts": attempt + 1}
                    log({"exit": ctl["route_name"], "account": rid, "kind": e.kind, "refusal": is_ref, "error": msg[-200:]})
                    if is_ref:
                        on_refusal(rid, e)
                    if e.kind == "empty":
                        empties += 1
                        if empties >= 3:
                            break
                        # a 204 is usually a retired id: retry on this worker only instead of
                        # pausing the whole run (which grew to 10 min per retired account)
                        time.sleep(10)
                        continue
                    pause()
            rec["exit"], rec["at"] = ctl["route_name"], round(time.time(), 1)
            with lock:
                st["calls"] += rec.get("calls", 0) + extra
                if rec["status"] == "captured":
                    st["done"] += 1
                    recent.append(time.time())
                    receipts.write(json.dumps(rec) + "\n")
                    receipts.flush()
                    if time.time() > ctl["until"] + 120:
                        ctl["delay"] = 30
                else:
                    st["no_roll" if rec["status"].startswith("no-roll") else "failed"] += 1
                    failed.write(json.dumps(rec) + "\n")
                    failed.flush()
        client.close()

    signal.signal(signal.SIGTERM, lambda s, f: stop.set())
    signal.signal(signal.SIGINT, lambda s, f: stop.set())
    if adaptive:
        ctl["target"] = adaptive["start"]
        ctl.update(win_start=time.time(), win_counts=STATS.counts(), hold_until=0.0, last_change=None, changes=[])
    # room for a control-file override above the cap (idle threads sleep)
    n_threads = max(adaptive["cap"] if adaptive else max(steps), MAX_THREADS)
    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n_threads)]
    for name, route, n in also_exits:
        threads += [threading.Thread(target=exit_worker, args=(name, route), daemon=True) for _ in range(n)]
    [t.start() for t in threads]
    last = 0
    def adapt():
        """Every window: +step if clean and p50 within 20% of the baseline; -step on 1-2 errors
        (not below floor); back to start and hold 15 min on 3+ errors; otherwise hold."""
        now = time.time()
        cur = STATS.counts()
        delta = {k: cur.get(k, 0) - ctl["win_counts"].get(k, 0) for k in set(cur) | set(ctl["win_counts"])}
        errors = {k: v for k, v in delta.items() if str(k) in ERROR_ANSWERS and v > 0}
        n_err = sum(errors.values())
        lat = STATS.snapshot(window=adaptive["window"])
        p50, before = lat["p50_s"], ctl["target"]
        # yield: while the other (gap) run holds its lock, this run's ceiling is yield_cap; when
        # that run finishes the configured cap applies again and the controller can climb back.
        yielding = bool(adaptive.get("yield_cap") and yield_lock and lock_held(yield_lock))
        cap = adaptive["yield_cap"] if yielding else adaptive["cap"]
        ctl["effective_cap"], ctl["yielding"] = cap, yielding
        tol = adaptive.get("tolerate", 0)
        if ctl["route_name"] != home_name:
            reason, new = "on a spare exit: no adaptation", before
        elif before > cap:
            new, reason = cap, (f"other run active: ceiling {cap} (cap {adaptive['cap']} when it finishes)" if yielding
                                else f"above cap {cap}")
        elif 0 < n_err <= tol:
            new, reason = before, f"{n_err} error(s) {errors}: hold (tolerates {tol}; the other run gives way first)"
        elif n_err >= 3:
            new = min(before, adaptive["start"]) if before > adaptive["start"] else max(adaptive["floor"], before - adaptive["step"])
            ctl["hold_until"] = now + adaptive["hold"]
            reason = f"{n_err} errors {errors}: drop to {new}, hold {adaptive['hold'] // 60} min"
        elif n_err:
            new = max(adaptive["floor"], before - adaptive["step"])
            reason = f"{n_err} error(s) {errors}: -{adaptive['step']}"
        elif now < ctl["hold_until"]:
            new, reason = before, "clean, holding after errors"
        elif p50 is None or p50 > adaptive["base_p50"] * 1.2:
            new, reason = before, f"clean but p50 {p50} s > 120% of baseline {adaptive['base_p50']} s"
        else:
            new = min(cap, before + adaptive["step"])
            reason = f"clean, p50 {p50} s within 20% of {adaptive['base_p50']} s: +{adaptive['step']}" if new > before else f"clean, at ceiling {cap}"
        window = {"calls": lat["calls_15min"], "p50_s": p50, "p95_s": lat["p95_s"], "errors": errors}
        with lock:
            ctl["target"] = new
            ctl["win_start"], ctl["win_counts"] = now, cur
            entry = {"at": now_s(), "from": before, "to": new, "reason": reason, "window": window}
            if new != before:
                ctl["last_change"] = entry
                ctl["changes"].append(entry)
            ctl["last_window"] = entry
        log({"exit": ctl["route_name"], "adaptive": entry})

    control_path = os.path.join(out, f"control{sfx}.json")
    ctl["control_mtime"] = None

    def read_control():
        """Live control: {"workers": N} pins the worker count now and pauses the controller;
        {"workers": null} (or no file) hands control back to the controller / fixed steps."""
        try:
            mt = os.path.getmtime(control_path)
        except OSError:
            mt = None
        if mt == ctl["control_mtime"]:
            return
        ctl["control_mtime"] = mt
        try:
            want = json.load(open(control_path)).get("workers") if mt else None
        except Exception as e:
            log({"control": f"unreadable {control_path}: {e!r}"})
            return
        before = ctl["target"]
        if want is None:
            if ctl.get("manual"):
                ctl["manual"] = False
                log({"control": "released: the controller decides again", "workers": before})
            return
        want = max(1, min(int(want), n_threads))
        with lock:
            ctl["manual"], ctl["target"] = True, want
            entry = {"at": now_s(), "from": before, "to": want, "reason": "control file"}
            ctl["last_change"] = entry
            ctl.setdefault("changes", []).append(entry)
        log({"control": f"workers pinned {before} -> {want}"})

    while any(t.is_alive() for t in threads):
        read_control()
        if adaptive and time.time() - ctl["win_start"] >= adaptive["window"]:
            if ctl.get("manual"):
                ctl["win_start"], ctl["win_counts"] = time.time(), STATS.counts()
                ctl["last_window"] = {"at": now_s(), "from": ctl["target"], "to": ctl["target"],
                                      "reason": "pinned by control file", "window": STATS.snapshot(window=adaptive["window"])}
            else:
                adapt()
        if duration and time.time() - t0 > duration:
            stop.set()
        if ctl["route"] != home_route and time.time() - ctl["last_direct_try"] > 1800:
            ctl["last_direct_try"] = time.time()
            if direct_ok():
                switch(home_route, home_name, steps[-1], f"{home_name} answers again")
            else:
                log({"exit": home_name, "retry": "still refused"})
        if time.time() - last >= 60:
            write_progress()
            last = time.time()
        time.sleep(1)
    write_progress()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    a = sub.add_parser("accounts")
    for x in ("ids", "accounts_csv", "out"):
        a.add_argument(x)
    a.add_argument("--mode", choices=("full", "light"), default="full")
    a.add_argument("--transport", choices=("h1", "h2"), default="h1", help="h2 needs httpx[http2] (run with ~/bexar-data/venv/bin/python)")
    a.add_argument("--workers", type=int, default=8)
    p = sub.add_parser("pilot")
    for x in ("seed_csv", "props", "out"):
        p.add_argument(x)
    p.add_argument("--mode", choices=("full", "light"), default="full")
    p.add_argument("--transport", choices=("h1", "h2"), default="h1", help="h2 needs httpx[http2] (run with ~/bexar-data/venv/bin/python)")
    p.add_argument("--workers", type=int, default=4)
    f = sub.add_parser("full")
    f.add_argument("accounts_csv")
    f.add_argument("out")
    f.add_argument("--mode", choices=("full", "light"), default="full")
    f.add_argument("--transport", choices=("h1", "h2"), default="h1", help="h2 needs httpx[http2] (run with ~/bexar-data/venv/bin/python)")
    f.add_argument("--workers", type=int, default=0, help="fixed worker count (no step-down)")
    f.add_argument("--steps", default="64,48,32", help="worker counts to step down through on refusals")
    f.add_argument("--spare", action="append", default=[], metavar="NAME=127.0.0.1:PORT")
    f.add_argument("--spare-workers", type=int, default=8)
    f.add_argument("--block-minutes", type=int, default=10)
    f.add_argument("--duration", type=int, default=0)
    f.add_argument("--tag", default="", help="second run: own lock/progress/receipts files with -<tag>")
    f.add_argument("--only", help="file of ids: capture only these")
    f.add_argument("--defer", help="file of ids: queue them last and leave them to the run holding --yield-lock")
    f.add_argument("--yield-lock", help="lock file of the other run (e.g. capture-run-gap.lock)")
    f.add_argument("--home", help="NAME=127.0.0.1:PORT: this run's normal exit (default: the direct tunnel)")
    f.add_argument("--defer-to", action="append", default=[], metavar="IDS_FILE=LOCK",
                   help="a share owned by another run: skipped while that run holds LOCK (repeatable)")
    f.add_argument("--stop-on-refusal", action="store_true", help="trials: stop at the first refusal")
    f.add_argument("--also-exit", action="append", default=[], metavar="NAME=127.0.0.1:PORT:N",
                   help="trial: an extra egress (bridge) with N workers next to the direct tunnel")
    f.add_argument("--parallel-years", action="store_true", help="send an account's rest-year calls at the same time")
    f.add_argument("--adaptive", action="store_true", help="5-minute worker controller (start=--workers or 32)")
    f.add_argument("--adapt-step", type=int, default=8)
    f.add_argument("--adapt-floor", type=int, default=16)
    f.add_argument("--adapt-cap", type=int, default=96)
    f.add_argument("--base-p50", type=float, default=0.62, help="32-worker baseline p50 (light mode: 0.62 s)")
    f.add_argument("--adapt-window", type=int, default=300)
    f.add_argument("--adapt-hold", type=int, default=900)
    f.add_argument("--yield-cap", type=int, default=0, help="ceiling while the --yield-lock run is alive (0: none)")
    f.add_argument("--tolerate", type=int, default=0, help="windows with this many errors or fewer hold instead of dropping")
    ns = ap.parse_args()
    global MODE, TRANSPORT
    MODE, TRANSPORT = ns.mode, ns.transport
    if ns.command == "accounts":
        want = open(ns.ids).read().split()
        rows = {r["request_identifier"]: r for r in csv.DictReader(open(ns.accounts_csv))}
        jobs = [(i, seed_bytes(rows[i]), 2027 if rows[i]["roll_years"] == "2027" else 2026) for i in want]
        small(jobs, ns.out, ns.workers)
    elif ns.command == "pilot":
        jobs = [(r["request_identifier"], {n: open(os.path.join(ns.props, r["request_identifier"], n), "rb").read()
                                            for n in ("parcel.json", "address.json")}, 2026)
                for r in csv.DictReader(open(ns.seed_csv))]
        small(jobs, ns.out, ns.workers)
    else:
        steps = [ns.workers] if ns.workers else [int(x) for x in ns.steps.split(",")]
        spares = [tuple(s.split("=", 1)) for s in ns.spare]
        adaptive = None
        if ns.adaptive:
            adaptive = {"start": ns.workers or 32, "step": ns.adapt_step, "floor": ns.adapt_floor, "cap": ns.adapt_cap,
                        "base_p50": ns.base_p50, "window": ns.adapt_window, "hold": ns.adapt_hold,
                        "yield_cap": ns.yield_cap, "tolerate": ns.tolerate}
            steps = [adaptive["start"]]
        global PARALLEL_YEARS
        PARALLEL_YEARS = ns.parallel_years
        also = []
        for x in ns.also_exit:
            name, rest = x.split("=", 1)
            route, _, n = rest.rpartition(":")
            also.append((name, route, int(n)))
        ids = lambda f: set(open(f).read().split()) if f else None
        home = ("direct", None)
        if ns.home:
            name, route = ns.home.split("=", 1)
            ip = bridge_exit_ip(route)
            if not ip:
                sys.exit(f"home exit {name} ({route}) failed the am.i.mullvad.net check; not starting")
            home = (name, route)
        full(ns.accounts_csv, ns.out, steps, spares, ns.spare_workers, ns.duration, ns.block_minutes, ns.stop_on_refusal,
             adaptive, also, ns.tag, ids(ns.only), ids(ns.defer),
             os.path.join(ns.out, ns.yield_lock) if ns.yield_lock and not os.path.isabs(ns.yield_lock) else ns.yield_lock, home,
             [(ids(x.split("=", 1)[0]), x.split("=", 1)[1] if os.path.isabs(x.split("=", 1)[1]) else os.path.join(ns.out, x.split("=", 1)[1]))
              for x in ns.defer_to])


if __name__ == "__main__":
    main()
