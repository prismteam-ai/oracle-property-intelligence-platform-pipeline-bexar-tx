"""Bexar Tax Office (ACT webdev) full capture: the levy page of every BCAD account.

One GET per account, the only page that carries 2003-2020 levy, market value and exemptions:
  https://bexar.acttax.com/act_webdev/bexar/reports/jurisdictiondetail.jsp?can={CAN}&ownerno=0
CAN = BCAD Geographic ID without dashes. Accounts come only from the BCAD account list
(<accounts-dir>/raw/2026/<neighborhood>.json, written by the BCAD session); the directory is
rescanned every minute and new neighborhoods are queued until all codes in
neighborhood-types.json are present.

Exits (--exit, repeatable; default: direct only):
  direct                         the machine's own route (the operator's Mullvad tunnel)
  <name>=<socks-host>:<port>     a SOCKS5 proxy; the target hostname is resolved by the proxy
                                 (socks5h). Approved: Mullvad relay SOCKS5 proxies, no login.
At start every exit is checked against https://am.i.mullvad.net/json through itself; an exit
that fails the check or shares an exit address with an earlier one is skipped. Every exit runs
--workers workers on one shared queue.

Politeness, per exit:
  - any retryable outcome pauses that exit's workers (5 s, doubling while errors repeat within
    2 min, up to 300 s; Retry-After honoured); the account goes back on the shared queue;
  - refusals = HTTP 429, HTTP 403, connection refused/reset by the server or proxy, empty page.
    An exit with >= 3 refusals within 10 min is dropped (direct is never dropped, only paused);
  - if more than one exit has a refusal within 10 min, every proxy exit is dropped and the run
    continues on direct only.
  Each account gets up to 6 attempts in total (any exits) before it is FAILED.

Store (<out>):
  pages/<can[0:3]>/<can[3:6]>/<can>.html.gz   full page as received, gzipped
  receipts/receipts-<run>.jsonl               one line per finished account (append-only), with
                                              the exit name and exit address that fetched it
  progress.json                               rewritten every 60 s, per-exit counts included
  capture.lock                                pid of the running capture; a second start refuses
Resume: every account with a READY or NO_ACCOUNT receipt is skipped on restart; FAILED ones
are retried. SIGTERM or SIGINT stops cleanly: in-flight accounts finish or are left for the
next start.

Readiness (full page): 'Account No.:' followed by the CAN and the 'Tax Levy' header, and the
ACT content markers present. 'Invalid account' -> NO_ACCOUNT (not on the Tax Office roll).

Usage:
  full_capture.py --accounts <dir> --out <dir> --workers N [--exit direct] [--exit name=host:port ...]
                  [--limit N] [--run-id ID] [--no-follow]
"""
import argparse, gzip, hashlib, http.client, json, os, queue, random, re, signal, socket, ssl, sys, threading, time

HOST = "bexar.acttax.com"
PATH = "/act_webdev/bexar/reports/jurisdictiondetail.jsp"
URL = f"https://{HOST}{PATH}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "identity",
    "Connection": "keep-alive",
}
START, END = "<!-- ACT: Start Content -->", "<!-- ACT: End Content -->"
MAX_ATTEMPTS = 6
REFUSALS = {"RETRY_429", "RETRY_HTTP_403", "RETRY_REFUSED", "RETRY_EMPTY"}
DROP_REFUSALS, WINDOW = 3, 600


def now(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def request_of(can):
    # Exactly the request made; becomes source_http_request on every record of the account.
    return {"method": "GET", "url": URL, "multiValueQueryString": {"can": [can], "ownerno": ["0"]}}


def classify(status, html, can):
    if status == 429:
        return "RETRY_429"
    if status != 200:
        return f"RETRY_HTTP_{status}"
    if not html or len(html) < 2000:
        return "RETRY_EMPTY"
    if "Invalid account" in html:
        return "NO_ACCOUNT"
    i, j = html.find(START), html.find(END)
    if i < 0 or j <= i:
        return "RETRY_PARTIAL"
    body = html[i:j]
    if "An error has occurred" in body:
        return "RETRY_SERVER_ERROR"
    if not re.search(r"Account No\.:\s*</b>\s*(?:&nbsp;)?\s*" + can, body) or "Tax Levy" not in body:
        return "RETRY_NOT_READY"
    return "READY"


# ---------- SOCKS5 (RFC 1928, no auth, domain-name CONNECT = socks5h) ----------
class SocksError(ConnectionRefusedError):
    pass


def _recv(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise SocksError("SOCKS5 proxy closed the connection")
        b += c
    return b


def socks5_connect(phost, pport, host, port, timeout):
    s = socket.create_connection((phost, pport), timeout=timeout)
    try:
        s.sendall(b"\x05\x01\x00")
        if _recv(s, 2) != b"\x05\x00":
            raise SocksError("SOCKS5 proxy refused no-auth")
        h = host.encode("idna")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(h)]) + h + port.to_bytes(2, "big"))
        ver, rep, _, atyp = _recv(s, 4)
        if rep != 0:
            raise SocksError(f"SOCKS5 CONNECT failed, reply {rep}")
        _recv(s, {1: 4, 4: 16}.get(atyp, 0) or _recv(s, 1)[0])
        _recv(s, 2)
        return s
    except BaseException:
        s.close()
        raise


class SocksHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, proxy, **kw):
        super().__init__(host, **kw)
        self._proxy = proxy

    def connect(self):
        sock = socks5_connect(self._proxy[0], self._proxy[1], self.host, self.port or 443, self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def new_conn(host, proxy, timeout=45):
    ctx = ssl.create_default_context()
    if proxy:
        return SocksHTTPSConnection(host, proxy, timeout=timeout, context=ctx)
    return http.client.HTTPSConnection(host, timeout=timeout, context=ctx)


def exit_address(proxy):
    c = new_conn("am.i.mullvad.net", proxy, timeout=20)
    try:
        c.request("GET", "/json", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"})
        r = c.getresponse()
        d = json.loads(r.read())
        return {"ip": d.get("ip"), "city": d.get("city"), "mullvad_exit": d.get("mullvad_exit_ip_hostname")}
    finally:
        c.close()


class Exit:
    def __init__(self, name, proxy):
        self.name, self.proxy = name, proxy
        self.addr = None
        self.lock = threading.Lock()
        self.until = 0.0
        self.level = 0
        self.last_err = 0.0
        self.active = True
        self.dropped = None
        self.refusal_ts = []
        self.times = []
        self.c = {"done": 0, "ready": 0, "no_account": 0, "retries": 0, "http_429": 0, "refusals": 0, "empty": 0,
                  "errors": {}}

    def wait(self, stop):
        while not stop.is_set() and self.active:
            d = self.until - time.time()
            if d <= 0:
                return
            time.sleep(min(d, 1.0))

    def hit(self, kind, retry_after=None):
        with self.lock:
            t = time.time()
            self.c["retries"] += 1
            self.c["errors"][kind] = self.c["errors"].get(kind, 0) + 1
            if kind == "RETRY_429":
                self.c["http_429"] += 1
            if kind == "RETRY_EMPTY":
                self.c["empty"] += 1
            if kind in REFUSALS:
                self.c["refusals"] += 1
                self.refusal_ts.append(t)
            self.level = min(self.level + 1, 7) if t - self.last_err < 120 else 1
            self.last_err = t
            pause = max(retry_after or 0, min(300, 5 * 2 ** (self.level - 1)))
            self.until = max(self.until, t + pause)
            return pause

    def recent_refusals(self, t):
        with self.lock:
            self.refusal_ts = [x for x in self.refusal_ts if x >= t - WINDOW]
            return len(self.refusal_ts)


class Capture:
    def __init__(self, a, exits):
        self.a = a
        self.out = a.out
        self.exits = exits
        self.q = queue.Queue()
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.known = {}
        self.final = {}
        self.failed = set()
        self.queued = set()
        self.attempts = {}
        self.seen_files = set()
        self.codes_total = None
        self.fallback = None
        self.started = time.time()
        self.new_done = 0
        self.new_failed = 0
        self.inflight = 0
        run = a.run_id or time.strftime("%Y%m%dT%H%M%S")
        os.makedirs(os.path.join(self.out, "receipts"), exist_ok=True)
        self.rfile = open(os.path.join(self.out, "receipts", f"receipts-{run}.jsonl"), "a", buffering=1)
        self.load_receipts()

    # ---------- state ----------
    def load_receipts(self):
        d = os.path.join(self.out, "receipts")
        for f in sorted(os.listdir(d)):
            if not f.endswith(".jsonl"):
                continue
            with open(os.path.join(d, f)) as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue  # torn last line after a crash
                    if r.get("status") in ("READY", "NO_ACCOUNT"):
                        self.final[r["prop_id"]] = r["status"]
                        self.failed.discard(r["prop_id"])
                    elif r.get("status") == "FAILED" and r["prop_id"] not in self.final:
                        self.failed.add(r["prop_id"])
        self.failed_prior = set(self.failed)

    def scan_accounts(self):
        base = self.a.accounts
        if self.codes_total is None:
            try:
                self.codes_total = len(json.load(open(os.path.join(base, "neighborhood-types.json"))))
            except (OSError, ValueError):
                pass
        rd = os.path.join(base, "raw", "2026")
        added = 0
        try:
            names = sorted(os.listdir(rd))
        except OSError:
            return 0
        for f in names:
            if not f.endswith(".json") or f in self.seen_files:
                continue
            try:
                doc = json.load(open(os.path.join(rd, f)))
            except (OSError, ValueError):
                continue  # still being written; next scan
            self.seen_files.add(f)
            for r in doc.get("rows", []):
                pid = str(r.get("Property ID", "")).strip()
                geo = str(r.get("Geographic ID", "")).strip()
                if not pid or not re.fullmatch(r"\d{5}-\d{3}-\d{4}", geo) or pid in self.known:
                    continue
                can = geo.replace("-", "")
                self.known[pid] = can
                if pid not in self.final:
                    self.enqueue(pid, can)
                    added += 1
        return added

    def enqueue(self, pid, can):
        with self.lock:
            if pid in self.queued:
                return
            self.queued.add(pid)
        self.q.put((pid, can))

    def list_complete(self):
        return self.codes_total is not None and len(self.seen_files) >= self.codes_total

    # ---------- fetching ----------
    def fetch(self, ex, conn_box, can):
        qs = f"?can={can}&ownerno=0"
        for reuse in (True, False):
            if conn_box[0] is None or not reuse:
                if conn_box[0] is not None:
                    conn_box[0].close()
                conn_box[0] = new_conn(HOST, ex.proxy)
            try:
                conn_box[0].request("GET", PATH + qs, headers=HEADERS)
                resp = conn_box[0].getresponse()
                body = resp.read()
                ra = resp.getheader("Retry-After")
                if resp.getheader("Connection", "").lower() == "close":
                    conn_box[0].close(); conn_box[0] = None
                return resp.status, body, ra
            except (http.client.RemoteDisconnected, BrokenPipeError) as e:
                conn_box[0].close(); conn_box[0] = None
                if not reuse:
                    raise
                continue  # stale keep-alive socket: one immediate reconnect
        raise RuntimeError("unreachable")

    def finish(self, pid, rec, ex):
        with self.lock:
            self.inflight -= 1
            self.queued.discard(pid)
            self.attempts.pop(pid, None)
            self.rfile.write(json.dumps(rec) + "\n")
            if rec["status"] == "FAILED":
                self.failed.add(pid); self.new_failed += 1
            else:
                self.final[pid] = rec["status"]; self.failed.discard(pid); self.new_done += 1
        if ex is not None and rec["status"] != "FAILED":
            with ex.lock:
                ex.c["done"] += 1
                ex.c["ready" if rec["status"] == "READY" else "no_account"] += 1
                ex.times.append((time.time(), rec["seconds"]))

    def requeue(self, pid, can):
        with self.lock:
            self.inflight -= 1
        self.q.put((pid, can))  # stays in self.queued

    def worker(self, ex):
        conn = [None]
        while not self.stop.is_set() and ex.active:
            ex.wait(self.stop)
            if self.stop.is_set() or not ex.active:
                break
            try:
                pid, can = self.q.get(timeout=1)
            except queue.Empty:
                continue
            with self.lock:
                if self.a.limit and self.new_done + self.inflight >= self.a.limit:
                    self.q.put((pid, can)); time.sleep(0.5); continue
                self.inflight += 1
                self.attempts[pid] = self.attempts.get(pid, 0) + 1
                attempt = self.attempts[pid]
            t = time.time()
            status, html, ra, err, body = None, "", None, None, b""
            try:
                status, body, ra = self.fetch(ex, conn, can)
                html = body.decode("utf-8", "replace")
                kind = classify(status, html, can)
            except (socket.timeout, TimeoutError):
                kind = "RETRY_TIMEOUT"
            except (ConnectionRefusedError, ConnectionResetError) as e:
                kind, err = "RETRY_REFUSED", f"{type(e).__name__}: {e}"[:200]
            except (OSError, http.client.HTTPException) as e:
                kind, err = "RETRY_CONN", f"{type(e).__name__}: {e}"[:200]
            if kind.startswith("RETRY") and conn[0] is not None:
                conn[0].close(); conn[0] = None
            secs = round(time.time() - t, 3)
            if kind in ("READY", "NO_ACCOUNT"):
                rel = None
                if kind == "READY":
                    rel = os.path.join("pages", can[0:3], can[3:6], f"{can}.html.gz")
                    p = os.path.join(self.out, rel)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    tmp = p + f".{threading.get_ident()}.tmp"
                    with gzip.open(tmp, "wb") as g:
                        g.write(body)  # bytes as received
                    os.replace(tmp, p)
                rec = {"prop_id": pid, "can": can, "status": kind, "http_status": status, "attempts": attempt,
                       "seconds": secs, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                       "page": rel, "fetched_at": now(), "exit": ex.name, "exit_ip": (ex.addr or {}).get("ip"),
                       "source_http_request": request_of(can)}
                self.finish(pid, rec, ex)
                continue
            # retryable: pause this exit, hand the account back to the shared queue
            try:
                ra_s = float(ra) if ra else None
            except ValueError:
                ra_s = None
            pause = ex.hit(kind, ra_s)
            self.log(f"[{ex.name}] {pid} {can} {kind} attempt {attempt} http={status} {err or ''} pause={pause}s")
            if attempt >= MAX_ATTEMPTS:
                self.finish(pid, {"prop_id": pid, "can": can, "status": "FAILED", "attempts": attempt,
                                  "last_error": kind, "fetched_at": now(), "exit": ex.name,
                                  "source_http_request": request_of(can)}, None)
            else:
                self.requeue(pid, can)
            self.check_exits()
        if conn[0] is not None:
            conn[0].close()

    def drop(self, ex, why):
        if ex.active and ex.proxy is not None:
            ex.active = False
            ex.dropped = {"at": now(), "reason": why}
            self.log(f"[{ex.name}] DROPPED: {why}")

    def check_exits(self):
        t = time.time()
        with self.lock:
            recent = {ex.name: ex.recent_refusals(t) for ex in self.exits}
            for ex in self.exits:
                if recent[ex.name] >= DROP_REFUSALS:
                    self.drop(ex, f"{recent[ex.name]} refusals within {WINDOW // 60} min")
            hit = [n for n, k in recent.items() if k > 0]
            if len(hit) > 1 and self.fallback is None:
                self.fallback = {"at": now(), "exits_refused": hit}
                self.log(f"FALLBACK to direct only: refusals on {hit} within {WINDOW // 60} min")
                for ex in self.exits:
                    self.drop(ex, "fallback: more than one exit refused within 10 min")

    # ---------- reporting ----------
    def log(self, msg):
        with open(os.path.join(self.out, "capture.log"), "a") as f:
            f.write(f"{now()} {msg}\n")

    @staticmethod
    def rate(times, t, started):
        win = [x for x in times if x[0] >= t - WINDOW]
        el = t - started
        r10 = len(win) / min(WINDOW, el) * 3600 if win and el > 0 else 0.0
        lat = sorted(s for _, s in win)
        return r10, len(times) / el * 3600 if el > 0 else 0.0, lat

    def progress(self, final=False):
        t = time.time()
        per = {}
        alltimes = []
        for ex in self.exits:
            with ex.lock:
                times = list(ex.times); c = json.loads(json.dumps(ex.c))
            alltimes += times
            r10, rall, lat = self.rate(times, t, self.started)
            per[ex.name] = {
                "proxy": f"{ex.proxy[0]}:{ex.proxy[1]}" if ex.proxy else None, "exit_ip": (ex.addr or {}).get("ip"),
                "exit_city": (ex.addr or {}).get("city"), "workers": self.a.workers,
                "state": "dropped" if not ex.active else ("backing_off" if ex.until > t else "active"),
                "dropped": ex.dropped, **c, "refusals_10min": ex.recent_refusals(t),
                "rate_per_hour_10min": round(r10), "rate_per_hour_run": round(rall),
                "latency_s_10min": {"p50": lat[len(lat) // 2] if lat else None,
                                    "p95": lat[int(0.95 * (len(lat) - 1))] if lat else None},
                "paused_until": now(ex.until) if ex.until > t else None,
            }
        r10, rall, lat = self.rate(sorted(alltimes), t, self.started)
        with self.lock:
            known = len(self.known)
            done = sum(1 for p in self.known if p in self.final)
            failed = sum(1 for p in self.known if p in self.failed)
            ready = sum(1 for p in self.known if self.final.get(p) == "READY")
            inflight = self.inflight
        remaining = known - done - failed
        rate = r10 or rall
        expected = known if self.list_complete() else max(known, 752257)
        doc = {
            "updated_at": now(), "started_at": now(self.started), "pid": os.getpid(),
            "state": "finished" if final else "running", "source": URL + "?can={CAN}&ownerno=0",
            "workers_per_exit": self.a.workers, "exits_active": [e.name for e in self.exits if e.active],
            "fallback_direct_only": self.fallback,
            "account_list": {"dir": self.a.accounts, "neighborhood_files": len(self.seen_files),
                             "neighborhood_codes": self.codes_total, "complete": self.list_complete(),
                             "accounts_known": known},
            "done": done, "ready": ready, "no_account": done - ready, "failed": failed, "remaining": remaining,
            "in_flight": inflight,
            "this_run": {"done": self.new_done, "failed": self.new_failed,
                         "retries": sum(p["retries"] for p in per.values()),
                         "http_429": sum(p["http_429"] for p in per.values()),
                         "refusals": sum(p["refusals"] for p in per.values()),
                         "empty": sum(p["empty"] for p in per.values())},
            "rate_per_hour": round(rate), "rate_per_hour_10min": round(r10), "rate_per_hour_run": round(rall),
            "latency_s_10min": {"p50": lat[len(lat) // 2] if lat else None,
                                "p95": lat[int(0.95 * (len(lat) - 1))] if lat else None},
            "eta_hours_known": round(remaining / rate, 2) if rate else None,
            "eta_hours_expected": round((expected - done - failed) / rate, 2) if rate else None,
            "eta_finish_utc": now(t + remaining / rate * 3600) if rate else None,
            "eta_basis": "known accounts" if self.list_complete() else
                         "list incomplete; expected total = max(known, 752,257 BCAD R+MH accounts)",
            "exits": per,
        }
        tmp = os.path.join(self.out, "progress.json.tmp")
        json.dump(doc, open(tmp, "w"), indent=1)
        os.replace(tmp, os.path.join(self.out, "progress.json"))
        return doc

    # ---------- main ----------
    def run(self):
        self.scan_accounts()
        for pid in sorted(self.failed_prior):
            if pid in self.known:
                self.enqueue(pid, self.known[pid])
        self.log(f"start exits={[(e.name, (e.addr or {}).get('ip')) for e in self.exits]} workers/exit={self.a.workers} "
                 f"limit={self.a.limit} known={len(self.known)} already_done={len(self.final)} queued={self.q.qsize()}")
        ts = [threading.Thread(target=self.worker, args=(ex,), daemon=True) for ex in self.exits for _ in range(self.a.workers)]
        for t in ts:
            t.start()
        last_scan = last_prog = time.time()
        while not self.stop.is_set():
            time.sleep(1)
            t = time.time()
            if t - last_scan >= 60 and not self.list_complete():
                n = self.scan_accounts(); last_scan = t
                if n:
                    self.log(f"account list: +{n} accounts ({len(self.seen_files)} neighborhoods)")
            if t - last_prog >= 60:
                self.progress(); last_prog = t
            with self.lock:
                idle = self.q.empty() and self.inflight == 0
                hit_limit = self.a.limit and self.new_done >= self.a.limit
            if hit_limit:
                break
            if idle and (self.list_complete() or self.a.no_follow):
                if not self.list_complete():
                    break
                self.scan_accounts()
                if self.q.empty():
                    break
        self.stop.set()
        for t in ts:
            t.join(timeout=60)
        doc = self.progress(final=True)
        self.log(f"stop done={doc['done']} failed={doc['failed']} remaining={doc['remaining']}")
        return doc


def parse_exit(s):
    if s == "direct":
        return Exit("direct", None)
    name, _, hp = s.partition("=")
    host, _, port = hp.rpartition(":")
    if not name or not host or not port.isdigit():
        raise SystemExit(f"bad --exit {s!r}: use direct or name=host:port")
    return Exit(name, (host, int(port)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--accounts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4, help="workers per exit")
    ap.add_argument("--exit", action="append", dest="exits")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--run-id")
    ap.add_argument("--no-follow", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    lock = os.path.join(a.out, "capture.lock")
    if os.path.exists(lock):
        try:
            other = int(open(lock).read().strip() or 0)
            os.kill(other, 0)
            sys.exit(f"another capture is running (pid {other}); refusing to start")
        except (ValueError, ProcessLookupError, PermissionError):
            pass
    open(lock, "w").write(str(os.getpid()))
    try:
        exits, seen = [], set()
        for ex in [parse_exit(s) for s in (a.exits or ["direct"])]:
            try:
                ex.addr = exit_address(ex.proxy)
            except Exception as e:  # check failed: skip this exit
                print(f"skip exit {ex.name}: check failed ({type(e).__name__}: {e})", file=sys.stderr); continue
            if not ex.addr.get("ip") or ex.addr["ip"] in seen:
                print(f"skip exit {ex.name}: exit address {ex.addr.get('ip')} missing or shared", file=sys.stderr); continue
            seen.add(ex.addr["ip"]); exits.append(ex)
            print(f"exit {ex.name}: {ex.addr}", file=sys.stderr)
        if not exits:
            sys.exit("no usable exit")
        cap = Capture(a, exits)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: cap.stop.set())
        doc = cap.run()
        print(json.dumps({k: doc[k] for k in ("done", "ready", "no_account", "failed", "remaining", "rate_per_hour_run",
                                               "this_run")}))
    finally:
        try:
            if int(open(lock).read().strip()) == os.getpid():
                os.remove(lock)
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    main()
