"""BCAD HGO capture through Elephant CLI 2 `prepare` (multi-request flows), one account at a time.

HGO answers HTTP 500 for a year an account did not exist in and 204 (empty body) for a retired
id, and `prepare` aborts a parcel on any non-2xx, so each account takes two flows:

  1. probe: detail Year=<current> + deed history. <current> is 2026, or 2027 for an account
     the BCAD account list shows only on the 2027 roll; a 2026 probe that fails falls back to
     2027.
  2. rest:  detail for every other year of 2021-2026 that the probe's RollHistory lists.

The probe's two responses are reused, not fetched again: the input the transform reads is the
union of both flows, keys ordered detail_<year> ascending, then deeds. That is the same input
the earlier capture produced with probe + full flow (detail per year + deeds again), minus the
repeated detail_<current> and deeds calls. property-taxing-jurisdiction-and-rate is not
requested: its rows equal the detail's TaxingJurisdictions (759/759 on the samples).

Readiness: every detail response is an object with PropertyId == id, Values.Year == year and a
non-empty RollHistory; deeds is a list. Calls are counted per flow: a flow that succeeds made
len(flow) requests, one that fails stopped at its first request (the detail).

Modes
  pilot <seed.csv> <props-dir> <out-dir> <cli>
      seed.csv has request_identifier; props-dir/<id>/{parcel,address}.json are the seed
      records (published Atlas seed). Writes <out-dir>/<id>.zip and receipts.json.
  full <accounts.csv> <out-dir> <cli> [--workers 32] [--limit N]
      accounts.csv from account_list.py. Seed records come from the BCAD account list only
      (the export request is their source_http_request). Writes
      <out-dir>/captures/<id[-3:]>/<id>.zip, receipts.jsonl, failed.jsonl and progress.json
      (every 60 s). Restartable: an account whose ZIP exists is skipped. HTTP 429, an empty
      body, a timeout or a 5xx other than a missing roll year pauses every worker (30 s,
      doubling to 10 min) and retries the account, at most 5 times.
"""
import argparse, concurrent.futures as cf, csv, hashlib, json, os, queue, re, signal, subprocess, sys, tempfile, threading, time, zipfile

B = "https://hgo.harrisgovern.com/bexar/api/property/property-details/"
EXPORT = "https://hgo.harrisgovern.com/bexar/api/property/property-search/advanced-search-zip"
YEARS = range(2021, 2027)


def detail(y):
    return {"key": f"detail_{y}", "request": {"method": "GET", "url": B + "property-detail-data",
            "multiValueQueryString": {"PropertyId": ["{{=it.request_identifier}}"], "Year": [str(y)]}}}


DEEDS = {"key": "deeds", "request": {"method": "GET", "url": B + "property-deed-history",
         "multiValueQueryString": {"propertyId": ["{{=it.request_identifier}}"]}}}


class Transient(Exception):
    """Throttling (429, timeout, 5xx) or an empty/invalid answer: back off and retry."""
    kind = "throttle"


class Empty(Transient):
    """2xx without a usable body (HGO answers 204 for retired ids, and may when overloaded)."""
    kind = "empty"


def prepare(cli, seed_zip, flow, out_zip, work, env=None):
    fp = os.path.join(work, f"flow-{len(flow)}-{flow[0]['key']}.json")
    json.dump({"requests": flow}, open(fp, "w"))
    t = time.time()
    try:
        p = subprocess.run([cli, "--json", "prepare", seed_zip, "--output-zip", out_zip,
                            "--multi-request-flow-file", fp], capture_output=True, text=True, timeout=600,
                           env=env)
    except subprocess.TimeoutExpired:
        e = Transient("prepare timed out"); e.from_prepare = 1
        raise e
    msg = (p.stdout + p.stderr).strip()[-300:]
    if p.returncode != 0:
        if re.search(r"\b429\b|Too Many Requests|timed? ?out|connection|50[234]\b", msg, re.I):
            e = Transient(msg); e.from_prepare = 1
            raise e
    return p.returncode, round(time.time() - t, 2), msg


def payload(out_zip, rid):
    with zipfile.ZipFile(out_zip) as z:
        return json.loads(z.read(f"{rid}.json"))


def detail_ok(doc, rid, y):
    r = (doc.get(f"detail_{y}") or {}).get("response")
    return isinstance(r, dict) and str(r.get("PropertyId")) == rid and (r.get("Values") or {}).get("Year") == y \
        and bool(r.get("RollHistory"))


def capture_account(rid, seed_zip, final, cli, first_year=2026, env=None):
    """Capture one account into `final` (a prepare-shaped ZIP). Returns a receipt.
    env: environment for prepare (HTTPS_PROXY selects the exit); None = inherit."""
    rec = {"request_identifier": rid, "calls": 0, "flows": []}
    work = tempfile.mkdtemp(prefix=f"bcad-{rid}-")
    try:
        return _capture(rec, rid, seed_zip, final, cli, first_year, work, env)
    except Transient as e:
        e.calls = rec["calls"] + getattr(e, "from_prepare", 0)
        raise
    finally:
        subprocess.run(["rm", "-rf", work])


def _capture(rec, rid, seed_zip, final, cli, first_year, work, env=None):
    if True:
        probe = os.path.join(work, "probe.zip")
        current = None
        for y in ([2026, 2027] if first_year == 2026 else [2027]):
            code, secs, msg = prepare(cli, seed_zip, [detail(y), DEEDS], probe, work, env)
            if code != 0:
                rec["calls"] += 1
                rec["flows"].append({"flow": f"probe_{y}", "exit": code, "seconds": secs, "error": msg})
                continue
            rec["calls"] += 2
            rec["flows"].append({"flow": f"probe_{y}", "exit": 0, "seconds": secs})
            doc = payload(probe, rid)
            if not detail_ok(doc, rid, y) or not isinstance(doc["deeds"].get("response"), list):
                raise Empty(f"probe_{y}: 2xx without a usable detail body (HTTP 204?)")
            current = y
            break
        if current is None:
            rec["status"] = "no-roll (HTTP 500 for 2026 and 2027)"
            return rec
        hist = {h.get("Year") for h in doc[f"detail_{current}"]["response"]["RollHistory"]}
        rest_years = sorted(y for y in YEARS if y in hist and y != current)
        merged = dict(doc)
        unavailable = []
        for attempt in (1, 2):
            if not rest_years:
                break
            rest = os.path.join(work, f"rest{attempt}.zip")
            code, secs, msg = prepare(cli, seed_zip, [detail(y) for y in rest_years], rest, work, env)
            rec["flows"].append({"flow": "rest" if attempt == 1 else "rest_retry", "years": rest_years, "exit": code,
                                 "seconds": secs, **({"error": msg} if code else {})})
            if code != 0:
                rec["calls"] += 1
                raise Transient(f"rest flow failed: {msg}")
            rec["calls"] += len(rest_years)
            more = payload(rest, rid)
            good = [y for y in rest_years if detail_ok(more, rid, y)]
            merged.update({f"detail_{y}": more[f"detail_{y}"] for y in good})
            # HGO answers 204 for some years RollHistory lists (e.g. 103500, 2021-2024): retry
            # those once after a pause, then record them as not served and keep the account.
            rest_years = [y for y in rest_years if y not in good]
            if rest_years and attempt == 1:
                time.sleep(5)
        unavailable = rest_years
        years = sorted(int(k[7:]) for k in merged if k.startswith("detail_"))
        ordered = {f"detail_{y}": merged[f"detail_{y}"] for y in years}
        ordered["deeds"] = merged["deeds"]
        os.makedirs(os.path.dirname(final) or ".", exist_ok=True)
        tmp = final + ".tmp"
        with zipfile.ZipFile(probe) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for n in src.namelist():
                if n != f"{rid}.json":
                    z.writestr(n, src.read(n))
            z.writestr(f"{rid}.json", json.dumps(ordered, indent=2))
        os.replace(tmp, final)
        if unavailable:
            rec["years_unavailable"] = unavailable
        rec.update(status="captured", current_year=current, years=years, bytes=os.path.getsize(final),
                   sha256=hashlib.sha256(open(final, "rb").read()).hexdigest())
        return rec


def seed_zip_from(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, obj in files.items():
            z.writestr(name, json.dumps(obj) if not isinstance(obj, (bytes, str)) else obj)


# ---------------------------------------------------------------- pilot mode
def pilot(seed_csv, props, out, cli, workers):
    os.makedirs(out, exist_ok=True)
    rows = list(csv.DictReader(open(seed_csv)))

    def one(row):
        rid = row["request_identifier"]
        work = tempfile.mkdtemp(prefix=f"seed-{rid}-")
        sz = os.path.join(work, "seed.zip")
        seed_zip_from(sz, {f: open(os.path.join(props, rid, f), "rb").read() for f in ("parcel.json", "address.json")})
        for attempt in range(5):
            try:
                rec = capture_account(rid, sz, os.path.join(out, f"{rid}.zip"), cli)
                break
            except Transient as e:
                rec = {"request_identifier": rid, "status": f"transient: {e}"}
                time.sleep(30 * (attempt + 1))
        print(rid, rec["status"], rec.get("years"), "calls", rec.get("calls"), flush=True)
        return rec

    t0 = time.time()
    with cf.ThreadPoolExecutor(workers) as ex:
        receipts = list(ex.map(one, rows))
    json.dump(receipts, open(os.path.join(out, "receipts.json"), "w"), indent=1)
    print(json.dumps({"accounts": len(rows), "wall_s": round(time.time() - t0, 1), "workers": workers,
                      "calls": sum(r.get("calls", 0) for r in receipts)}))


# ---------------------------------------------------------------- full mode
REFUSAL = re.compile(r"\b429\b|Too Many Requests|reset by peer|Connection reset|refused", re.I)
WINDOW = 600  # refusal window, seconds


def refusal(e):
    """429, an empty response or a connection reset counts as a refusal; timeouts and 5xx only back off."""
    return e.kind == "empty" or bool(REFUSAL.search(str(e)))


class Exit:
    """One egress: 'direct' (the tunnel) or a local bridge to a Mullvad SOCKS5 relay.
    Each exit backs off on its own; a proxy exit with 3 refusals in 10 min is dropped."""

    def __init__(self, name, proxy, workers):
        self.name, self.proxy, self.workers = name, proxy, workers
        self.env = None
        if proxy:
            self.env = {k: v for k, v in os.environ.items() if k.lower() not in ("https_proxy", "http_proxy", "all_proxy")}
            self.env["HTTPS_PROXY"] = proxy
        self.lock = threading.Lock()
        self.until, self.delay = 0.0, 30
        self.refusals, self.empties = [], []
        self.dropped, self.drop_reason = None, None
        self.done = self.failed = self.calls = self.backoffs = 0
        self.recent = []  # (finish time, seconds, calls)

    def wait(self):
        while not self.dropped:
            left = self.until - time.time()
            if left <= 0:
                return
            time.sleep(min(left, 5))

    def pause(self):
        with self.lock:
            self.backoffs += 1
            if time.time() >= self.until:
                self.until = time.time() + self.delay
                self.delay = min(self.delay * 2, 600)

    def ok(self):
        with self.lock:
            if time.time() > self.until + 120:
                self.delay = 30

    def refused(self, now):
        with self.lock:
            self.refusals = [t for t in self.refusals if t > now - WINDOW] + [now]
            return len(self.refusals)

    def stats(self, now):
        with self.lock:
            rec = [r for r in self.recent if r[0] > now - 900]
            self.recent = rec
            secs, calls = sum(r[1] for r in rec), sum(r[2] for r in rec)
            return {"proxy": self.proxy or "direct", "workers": self.workers,
                    "status": f"dropped {self.dropped}: {self.drop_reason}" if self.dropped else
                              ("paused" if self.until > now else "active"),
                    "done": self.done, "failed": self.failed, "calls": self.calls, "backoffs": self.backoffs,
                    "refusals_10min": len([t for t in self.refusals if t > now - WINDOW]),
                    "accounts_last_15min": len(rec),
                    "s_per_call_15min": round(secs / calls, 3) if calls else None}


def account_seed(row):
    """Seed records from the BCAD account list; the export request is their provenance."""
    y = int(row["seed_year"])
    req = {"method": "GET", "url": EXPORT,
           "multiValueQueryString": {"taxYear": [str(y)], "neighborhoodCode": [row["neighborhood_code"]]}}
    rid = row["request_identifier"]
    addr = {"country_code": "US", "request_identifier": rid, "source_http_request": req}
    if row["situs"].strip():
        addr["unnormalized_address"] = row["situs"].strip()
    return {"parcel.json": {"parcel_identifier": rid, "request_identifier": rid, "source_http_request": req},
            "address.json": addr}


def parse_exit(spec):
    """name=direct:32  or  name=http://127.0.0.1:18081:8"""
    name, rest = spec.split("=", 1)
    target, _, workers = rest.rpartition(":")
    return Exit(name, None if target == "direct" else target, int(workers))


def take_lock(out):
    """One capture per data directory: a second run (capture.py or capture_http.py) refuses to start."""
    import fcntl
    fh = open(os.path.join(out, "capture-run.lock"), "a+")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"another capture holds {out}/capture-run.lock; not starting")
    fh.seek(0); fh.truncate(); fh.write(str(os.getpid())); fh.flush()
    return fh


def full(accounts_csv, out, cli, exits, limit, duration):
    os.makedirs(os.path.join(out, "captures"), exist_ok=True)
    _lock = take_lock(out)  # held until the process exits
    rows = list(csv.DictReader(open(accounts_csv)))
    if limit:
        rows = rows[:limit]
    final = lambda rid: os.path.join(out, "captures", rid[-3:].rjust(3, "0"), f"{rid}.zip")
    todo = [r for r in rows if not os.path.exists(final(r["request_identifier"]))]
    q = queue.Queue()
    for r in todo:
        q.put(r)
    st = {"total": len(rows), "done_before_start": len(rows) - len(todo), "done": 0, "failed": 0, "no_roll": 0,
          "calls": 0, "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    lock, t0 = threading.Lock(), time.time()
    stop = threading.Event()            # no new accounts (signal, --duration, queue empty)
    events = []                         # (time, exit name) of refusals, for the fallback rule
    fallback = {"at": None}
    recent = []
    receipts = open(os.path.join(out, "receipts.jsonl"), "a")
    failed = open(os.path.join(out, "failed.jsonl"), "a")
    backoff = open(os.path.join(out, "backoff.jsonl"), "a")
    by_name = {x.name: x for x in exits}

    def log(obj):
        with lock:
            backoff.write(json.dumps(obj) + "\n")
            backoff.flush()

    def drop(x, why):
        if x.proxy and not x.dropped:
            x.dropped, x.drop_reason = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), why
            log({"at": x.dropped, "exit": x.name, "dropped": why})

    def on_refusal(x, rid, e):
        now = time.time()
        n = x.refused(now)
        with lock:
            events[:] = [ev for ev in events if ev[0] > now - WINDOW] + [(now, x.name)]
            exits_refused = {name for _, name in events}
        if n >= 3:
            drop(x, f"{n} refusals in 10 min")
        if len(exits_refused) > 1 and not fallback["at"]:
            fallback["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            for y in exits:
                drop(y, f"fallback to direct: refusals on {sorted(exits_refused)} within 10 min")
            log({"at": fallback["at"], "fallback": "direct only", "exits_refused": sorted(exits_refused)})

    def write_progress():
        now = time.time()
        with lock:
            while recent and recent[0] < now - 900:
                recent.pop(0)
            window = min(900, now - t0)
            rate = len(recent) / window * 3600 if window > 60 else None
            finished = st["done_before_start"] + st["done"]
            remaining = st["total"] - finished - st["failed"] - st["no_roll"]
            doc = {**st, "finished_total": finished, "remaining": remaining,
                   "workers": sum(x.workers for x in exits if not x.dropped),
                   "rate_per_hour_15min": int(rate) if rate else None,
                   "rate_per_hour_overall": int(st["done"] / (now - t0) * 3600) if now - t0 > 60 else None,
                   "calls_per_account": round(st["calls"] / max(1, st["done"] + st["failed"] + st["no_roll"]), 2),
                   "eta_hours": round(remaining / rate, 1) if rate else None,
                   "eta_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + remaining / rate * 3600)) if rate else None,
                   "fallback_to_direct_at": fallback["at"], "stopping": stop.is_set(),
                   "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "pid": os.getpid()}
        doc["exits"] = {x.name: x.stats(now) for x in exits}
        tmp = os.path.join(out, "progress.json.tmp")
        json.dump(doc, open(tmp, "w"), indent=1)
        os.replace(tmp, os.path.join(out, "progress.json"))

    def one(x, row):
        rid = row["request_identifier"]
        work = tempfile.mkdtemp(prefix=f"seed-{rid}-")
        sz = os.path.join(work, "seed.zip")
        seed_zip_from(sz, account_seed(row))
        first = 2027 if row["roll_years"] == "2027" else 2026
        rec, calls, empties, t_start = None, 0, 0, time.time()
        try:
            for attempt in range(5):
                x.wait()
                if x.dropped:
                    return "requeue"
                try:
                    rec = capture_account(rid, sz, final(rid), cli, first, x.env)
                    x.ok()
                    break
                except Transient as e:
                    calls += getattr(e, "calls", 1)
                    is_ref = refusal(e)
                    rec = {"request_identifier": rid, "status": "failed", "exit": x.name, "kind": e.kind,
                           "error": str(e)[-300:], "attempts": attempt + 1}
                    log({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "exit": x.name, "account": rid,
                         "kind": e.kind, "refusal": is_ref, "error": str(e)[-200:]})
                    if is_ref:
                        on_refusal(x, rid, e)
                    if e.kind == "empty":
                        empties += 1
                        if empties >= 3:
                            break
                    x.pause()
        finally:
            subprocess.run(["rm", "-rf", work])
        rec["exit"] = x.name
        rec["at"] = round(time.time(), 1)
        spent = sum(f.get("seconds", 0) for f in rec.get("flows", []))
        with lock:
            n_calls = rec.get("calls", 0) + calls
            st["calls"] += n_calls
            x.calls += n_calls
            if rec["status"] == "captured":
                st["done"] += 1
                x.done += 1
                recent.append(time.time())
                receipts.write(json.dumps(rec) + "\n")
                receipts.flush()
            else:
                st["no_roll" if rec["status"].startswith("no-roll") else "failed"] += 1
                x.failed += 1
                failed.write(json.dumps(rec) + "\n")
                failed.flush()
        with x.lock:
            x.recent.append((time.time(), spent, rec.get("calls", 0)))
        return "done"

    def worker(x):
        while not stop.is_set() and not x.dropped:
            try:
                row = q.get_nowait()
            except queue.Empty:
                return
            if one(x, row) == "requeue":
                q.put(row)

    def on_signal(signum, frame):
        stop.set()

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    threads = [threading.Thread(target=worker, args=(x,), daemon=True) for x in exits for _ in range(x.workers)]
    for t in threads:
        t.start()
    last = 0
    while any(t.is_alive() for t in threads):
        if duration and time.time() - t0 > duration:
            stop.set()
        if time.time() - last >= 60:
            write_progress()
            last = time.time()
        time.sleep(1)
    write_progress()




def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("pilot")
    for a in ("seed_csv", "props", "out", "cli"):
        p.add_argument(a)
    p.add_argument("--workers", type=int, default=int(os.environ.get("WORKERS", "1")))
    f = sub.add_parser("full")
    for a in ("accounts_csv", "out", "cli"):
        f.add_argument(a)
    f.add_argument("--workers", type=int, default=32, help="direct workers when no --exit is given")
    f.add_argument("--exit", action="append", default=[], metavar="NAME=direct:N|NAME=http://127.0.0.1:PORT:N",
                   help="an egress and its worker count; repeat for several (proxies via socks_bridge.py)")
    f.add_argument("--limit", type=int, default=0)
    f.add_argument("--duration", type=int, default=0, help="stop taking accounts after this many seconds")
    a = ap.parse_args()
    if a.mode == "pilot":
        pilot(a.seed_csv, a.props, a.out, a.cli, a.workers)
    else:
        exits = [parse_exit(e) for e in a.exit] or [Exit("direct", None, a.workers)]
        full(a.accounts_csv, a.out, a.cli, exits, a.limit, a.duration)


if __name__ == "__main__":
    main()
