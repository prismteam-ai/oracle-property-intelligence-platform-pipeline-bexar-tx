#!/usr/bin/env python3
"""Full capture of the supported Bexar city permit sources (pilot 2 passed), resumable.

Sources and rates (measured in stage 1 / pilot 2, direct US VPN egress, no proxy):
  Cloudpermit Balcones Heights  POST search-applications, paged by total-count (plain JSON)
  Bexar SWQ layer               ArcGIS query paged by resultOffset until exceededTransferLimit
                                is false (captured for the record; never linked: operator default)
  Leon Valley                   every monthly "permits issued" PDF listed on the city's index
                                pages, 1 s spacing
  SmartGov Converse + Universal City
                                enumeration: one browser session, one city at a time, 2 s between
                                pages (smartgov-enumerate.mjs; a stale page backs off, never ends);
                                details: 4 workers (smartgov-capture.mjs, chunks of 25 GUIDs)
Resumable: every capture is skipped when its receipt exists and is ready/200.
<root>/progress.json is rewritten every minute (done, failed, remaining, rate per hour, ETA,
refusals, back-off). Back-off is shared: on HTTP 429/403, an error or a not-ready/empty page the
pause doubles (60 s .. 30 min) and resets after successes.

usage: python3 -I full_capture.py --root ~/bexar-data/city-permits [--workers 4]
env:   PLAYWRIGHT_DIR (dir holding node_modules/playwright), HS (chrome-headless-shell)
"""
import argparse, concurrent.futures as cf, datetime as dt, glob, hashlib, html, json, os, re, subprocess, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
CP_URL = "https://us.cloudpermit.com/api/command/public-records/search-applications"
SWQ_URL = "https://maps.bexar.org/arcgis/rest/services/PW/SWQ_Permits/MapServer/0/query"
LV_INDEX = ["https://www.leonvalleytexas.gov/planning/page/permits-issued"] + \
           [f"https://www.leonvalleytexas.gov/planning/page/{y}-permits" for y in range(2021, 2026)]
JURS = ["converse", "universal-city"]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


class Run:
    def __init__(self, root, workers):
        self.root, self.workers = root, workers
        self.lock = threading.Lock()
        self.backoff, self.backoff_until, self.refusals, self.errors = 0, 0.0, 0, 0
        self.events = []
        self.phase = "starting"
        self.static = {}
        self.started = time.time()
        self.failed = set()
        self.logf = open(os.path.join(root, "capture.log"), "a")

    def log(self, **kw):
        with self.lock:
            self.logf.write(json.dumps({"t": now(), **kw}) + "\n"); self.logf.flush()

    def penalize(self, why, refusal=False):
        with self.lock:
            if refusal: self.refusals += 1
            else: self.errors += 1
            self.backoff = 60 if not self.backoff else min(self.backoff * 2, 1800)
            self.backoff_until = time.time() + self.backoff
        self.log(backoff_s=self.backoff, why=why[:300])

    def ok(self, n=1):
        with self.lock:
            self.events.append((time.time(), n))
            if self.backoff and time.time() > self.backoff_until: self.backoff = 0

    def wait(self):
        while True:
            with self.lock: left = self.backoff_until - time.time()
            if left <= 0: return
            time.sleep(min(left, 10))

    # ---- plain HTTP with receipt ----
    def http(self, path, req, attempts=5):
        rp = path.rsplit(".", 1)[0] + ".receipt.json"
        if os.path.exists(rp) and json.load(open(rp)).get("http_status") == 200 and os.path.getsize(path):
            return json.load(open(rp)), True
        for a in range(attempts):
            self.wait()
            data = json.dumps(req["json"]).encode() if "json" in req else None
            url = req["url"]
            if "multiValueQueryString" in req:
                url += "?" + "&".join(f"{k}={urllib.request.quote(v[0])}" for k, v in req["multiValueQueryString"].items())
            h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
            if data: h.update({"content-type": "application/json", "accept": "application/json"})
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=req["method"]), timeout=120) as r:
                    body, st = r.read(), r.status
            except urllib.error.HTTPError as e:
                body, st = b"", e.code
            except Exception as e:
                body, st = b"", 0; self.log(error=str(e)[:200], url=url)
            if st == 200 and body:
                open(path, "wb").write(body)
                rec = {"source_http_request": req, "http_status": st, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "captured_at": now()}
                json.dump(rec, open(rp, "w"), indent=1); self.ok(); return rec, False
            self.penalize(f"HTTP {st} {url}", refusal=st in (403, 429))
        return None, False

    def cloudpermit(self):
        d = os.path.join(self.root, "cloudpermit"); os.makedirs(d, exist_ok=True)
        skip, total, got = 0, None, 0
        while total is None or skip < total:
            body = {"domain-group-id": "US-TX05384", "permit-types": ["permit-type/B", "permit-type/P"], "skip": skip, "limit": 50, "sort-condition": ["submitted", "desc"]}
            f = os.path.join(d, f"search-applications-skip{skip:05d}.json")
            rec, _ = self.http(f, {"method": "POST", "url": CP_URL, "headers": {"content-type": "application/json"}, "json": body})
            if not rec: self.static["cloudpermit"] = "failed"; return
            j = json.load(open(f)); total = j["total-count"]; got += len(j["results"]); skip += 50
            if not j["results"]: break
        self.static["cloudpermit"] = {"records": got, "total_count": total}

    def swq(self):
        d = os.path.join(self.root, "swq"); os.makedirs(d, exist_ok=True)
        off, n = 0, 0
        while True:
            q = {"where": ["1=1"], "outFields": ["*"], "returnGeometry": ["true"], "outSR": ["4326"], "orderByFields": ["OBJECTID ASC"], "f": ["json"], "resultOffset": [str(off)]}
            f = os.path.join(d, f"swq-{off:05d}.json")
            rec, _ = self.http(f, {"method": "GET", "url": SWQ_URL, "multiValueQueryString": q})
            if not rec: self.static["swq"] = "failed"; return
            j = json.load(open(f)); k = len(j.get("features", [])); n += k
            if not j.get("exceededTransferLimit") or not k: break
            off += k
        self.static["swq"] = {"features": n, "linked": "never (operator default)"}

    def leon_valley(self):
        d = os.path.join(self.root, "leon-valley"); os.makedirs(d, exist_ok=True)
        urls = []
        for i, u in enumerate(LV_INDEX):
            f = os.path.join(d, f"index-{i}.html")
            rec, _ = self.http(f, {"method": "GET", "url": u})
            if not rec: continue
            page = open(f, encoding="utf-8", errors="replace").read()
            for h in re.findall(r'href="([^"]+\.pdf)"', page, re.I):
                h = html.unescape(h); h = h if h.startswith("http") else "https://www.leonvalleytexas.gov" + h
                # every report PDF attached to the Planning & Zoning permit pages (names vary: jan24.pdf ...)
                if "/fileattachments/planning_amp_zoning/" in h and h not in urls: urls.append(h)
        known = os.path.join(d, "known-urls.txt")  # earlier discovery (stage 1); union, never a substitute
        if os.path.exists(known):
            for u in (l.strip() for l in open(known)):
                if u and u not in urls: urls.append(u)
        json.dump(urls, open(os.path.join(d, "pdf-urls.json"), "w"), indent=0)
        ok = 0
        for u in urls:
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", u.rsplit("/", 1)[1])
            rec, cached = self.http(os.path.join(d, name), {"method": "GET", "url": u})
            ok += bool(rec)
            if rec and not cached: time.sleep(1)
        self.static["leon-valley"] = {"pdfs_listed": len(urls), "pdfs_captured": ok}

    # ---- SmartGov ----
    def enumerate(self, jur):
        out = os.path.join(self.root, "smartgov", "ids", jur)
        for a in range(40):
            self.wait()
            p = subprocess.run(["node", os.path.join(HERE, "smartgov-enumerate.mjs"), jur, out], capture_output=True, text=True)
            if os.path.exists(os.path.join(out, "done.json")): return
            tail = (p.stdout + p.stderr)[-300:]
            # exit 4 = stale pages (throttle): a refusal; anything else an error. Both back off.
            self.penalize(f"enumerate {jur} exit {p.returncode}: {tail}", refusal=p.returncode == 4 or bool(re.search(r"\b(429|403)\b", tail)))

    def guids(self):
        res = []
        for jur in JURS:
            for f in sorted(glob.glob(os.path.join(self.root, "smartgov", "ids", jur, "page-*.json"))):
                res += [(g, jur) for g in json.load(open(f))["ids"]]
        return list(dict.fromkeys(res))

    def detail_ready(self, g):
        r = os.path.join(self.root, "smartgov", "details", g, "receipt.json")
        return os.path.exists(r) and json.load(open(r)).get("ready") is True

    def detail_chunk(self, chunk, i):
        self.wait()
        seed = os.path.join(self.root, "smartgov", "chunks", f"chunk-{i:05d}.csv")
        os.makedirs(os.path.dirname(seed), exist_ok=True)
        with open(seed, "w") as f:
            f.write("request_identifier,jurisdiction,record_guid,detail_url\n")
            for g, j in chunk: f.write(f"{g},{j},{g},\n")
        p = subprocess.run(["node", os.path.join(HERE, "smartgov-capture.mjs"), seed, os.path.join(self.root, "smartgov", "details")],
                           capture_output=True, text=True, timeout=3600)
        bad = 0
        for line in p.stdout.splitlines():
            parts = line.split()
            if len(parts) != 5: continue
            g, _, st, ready, _ = parts
            if ready == "true" and st == "200": self.ok()
            else:
                bad += 1
                self.penalize(f"smartgov {g} status {st} ready {ready}", refusal=st in ("429", "403"))
        if p.returncode: self.penalize(f"smartgov chunk {i} exit {p.returncode}: {p.stderr[-200:]}")

    def details(self):
        for rnd in range(4):
            todo = [x for x in self.guids() if not self.detail_ready(x[0])]
            if not todo: return
            chunks = [todo[i:i + 25] for i in range(0, len(todo), 25)]
            with cf.ThreadPoolExecutor(self.workers) as ex:
                list(ex.map(lambda a: self.detail_chunk(*a), [(c, rnd * 100000 + i) for i, c in enumerate(chunks)]))
        self.failed = {g for g, _ in self.guids() if not self.detail_ready(g)}

    # ---- progress ----
    def progress(self):
        gs = self.guids(); ready = sum(1 for g, _ in gs if self.detail_ready(g))
        enum = {j: (json.load(open(os.path.join(self.root, "smartgov", "ids", j, "done.json"))) if os.path.exists(os.path.join(self.root, "smartgov", "ids", j, "done.json"))
                    else {"pages_so_far": len(glob.glob(os.path.join(self.root, "smartgov", "ids", j, "page-*.json")))}) for j in JURS}
        with self.lock:
            t = time.time(); recent = [e for e in self.events if e[0] > t - 1800]
            span = max(60.0, t - recent[0][0]) if recent else None
            rph = sum(e[1] for e in recent) / span * 3600 if recent else 0.0
            enum_done = all("pages" in v for v in enum.values())
            remaining = (len(gs) - ready) if enum_done else None
            doc = {"source": "Bexar city permits (Converse, Universal City SmartGov; Leon Valley; Balcones Heights; SWQ)",
                   "updated_at": now(), "pid": os.getpid(), "phase": self.phase, "workers": self.workers,
                   "static": self.static, "smartgov_enumeration": enum,
                   "done": ready, "failed": len(self.failed), "remaining": remaining, "guids_known": len(gs),
                   "rate_per_hour": int(rph), "eta_hours": round(remaining / rph, 2) if (rph and remaining is not None) else None,
                   "refusals": self.refusals, "errors": self.errors, "backoff_s": self.backoff,
                   "elapsed_hours": round((t - self.started) / 3600, 2), "complete": self.phase == "complete"}
        tmp = os.path.join(self.root, "progress.json.tmp"); json.dump(doc, open(tmp, "w"), indent=1)
        os.replace(tmp, os.path.join(self.root, "progress.json"))

    def run(self):
        stop = threading.Event()
        def tick():
            while not stop.is_set():
                try: self.progress()
                except Exception as e: self.log(progress_error=str(e)[:200])
                stop.wait(60)
        threading.Thread(target=tick, daemon=True).start()
        self.phase = "static"; self.cloudpermit(); self.swq(); self.leon_valley()
        self.phase = "smartgov-enumeration"
        for jur in JURS: self.enumerate(jur)  # one city at a time (both hosts throttled together)
        self.phase = "smartgov-details"; self.details()
        self.phase = "complete"; stop.set(); self.progress()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(); root = os.path.expanduser(a.root); os.makedirs(root, exist_ok=True)
    Run(root, a.workers).run()


if __name__ == "__main__":
    main()
