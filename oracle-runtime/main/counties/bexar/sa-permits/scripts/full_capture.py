#!/usr/bin/env python3
"""Full export capture of the San Antonio Legacy Permit Data Portal (exports only, no detail pages).

Windows: 7-day issued-date windows from --start to --end (default 1998-01-01 .. 2021-12-31),
never crossing --boundary-after (2020-11-29): rows issued from 2020-11-30 on are the post-cutover
legacy rows that are checked against the published permits later (sa_dedupe.py).
Each window runs `node lpdp-capture.mjs export "<MM/DD/YYYY - MM/DD/YYYY>"` (approved browser
profile, one browser per call). Completeness: the XLSX row count must equal the portal's
reported item count; a short or failed multi-day window is split into single days and requeued,
so no export is silently truncated. A single day with no rows is recorded as empty (holidays).

Resumable: <root>/state.json holds every window's status; rerunning skips done windows.
<root>/progress.json is rewritten every minute: done, failed, remaining, rows, rates per hour,
ETA, refusals, back-off. Back-off is shared by all workers: on a refusal (HTTP 429/403, "rate",
"Too Many"), an error or an unexpected empty result the pause doubles (60 s .. 30 min) and resets
after successes.

usage: python3 -I full_capture.py --root ~/bexar-data/sa-permits [--workers 4]
"""
import argparse, datetime as dt, json, os, re, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xlsx_rows import rows as xlsx_rows

HERE = os.path.dirname(os.path.abspath(__file__))
CAPTURE = os.path.join(HERE, "lpdp-capture.mjs")
REFUSAL = re.compile(r"\b(429|403)\b|rate.?limit|too many|access denied|forbidden", re.I)


def fmt(d):
    return d.strftime("%m/%d/%Y")


def windows(start, end, boundary, days=7):
    out, d = [], start
    while d <= end:
        e = min(d + dt.timedelta(days=days - 1), end)
        if d <= boundary < e:
            e = boundary
        out.append((d, e)); d = e + dt.timedelta(days=1)
    return out


def key(a, b):
    return f"{a.isoformat()}_{b.isoformat()}"


class Runner:
    def __init__(self, root, workers, start, end, boundary):
        self.root, self.workers = root, workers
        self.raw = os.path.join(root, "raw"); os.makedirs(self.raw, exist_ok=True)
        self.state_path = os.path.join(root, "state.json")
        self.lock = threading.Lock()
        self.state = json.load(open(self.state_path)) if os.path.exists(self.state_path) else {"windows": {}}
        for a, b in windows(start, end, boundary):
            self.state["windows"].setdefault(key(a, b), {"status": "pending"})
        self.backoff, self.backoff_until, self.refusals, self.errors = 0, 0.0, 0, 0
        self.events = []  # (time, rows) for rate
        self.started = time.time()
        self.log = open(os.path.join(root, "capture.log"), "a")

    def save(self):
        tmp = self.state_path + ".tmp"
        json.dump(self.state, open(tmp, "w"), indent=0); os.replace(tmp, self.state_path)

    def next(self):
        with self.lock:
            for k, w in sorted(self.state["windows"].items()):
                if w["status"] in ("pending", "retry") and w.get("not_before", 0) <= time.time():
                    w["status"] = "running"; return k
            return None

    def wait_backoff(self):
        while True:
            with self.lock:
                left = self.backoff_until - time.time()
            if left <= 0: return
            time.sleep(min(left, 10))

    def penalize(self, why):
        with self.lock:
            self.backoff = 60 if not self.backoff else min(self.backoff * 2, 1800)
            self.backoff_until = time.time() + self.backoff
            self.log.write(json.dumps({"t": time.time(), "backoff_s": self.backoff, "why": why[:200]}) + "\n"); self.log.flush()

    def ok(self):
        with self.lock:
            if self.backoff and time.time() > self.backoff_until: self.backoff = 0

    def run_one(self, k):
        a, b = (dt.date.fromisoformat(x) for x in k.split("_"))
        rng = f"{fmt(a)} - {fmt(b)}"
        env = dict(os.environ, OUT=self.raw)
        t0 = time.time()
        try:
            p = subprocess.run(["node", CAPTURE, "export", rng], env=env, capture_output=True, text=True, timeout=1500)
            out = p.stdout + p.stderr
        except subprocess.TimeoutExpired:
            out = "timeout"
        lines = [json.loads(l) for l in out.splitlines() if l.startswith("{")]
        good = [l for l in lines if l.get("ok")]
        errs = [l.get("err", "") for l in lines if not l.get("ok")] or ([] if good else [out[-300:]])
        w = self.state["windows"][k]
        w["attempts"] = w.get("attempts", 0) + 1; w["seconds"] = round(time.time() - t0, 1)
        if any(REFUSAL.search(e or "") for e in errs):
            with self.lock: self.refusals += 1
            self.penalize("refusal: " + errs[-1])
        if good:
            name = re.sub(r"\D+", "_", rng)
            f = os.path.join(self.raw, "export", f"issued_{name}.xlsx")
            n = max(0, len(list(xlsx_rows(f))) - 1)
            reported = good[-1].get("extra")
            if reported is not None and n != reported:
                self.split(k, a, b, f"rows {n} != reported {reported}"); return
            w.update(status="done", rows=n, reported=reported, file=os.path.relpath(f, self.root)); self.ok()
            with self.lock: self.events.append((time.time(), n))
        elif errs and all("no rows" in (e or "") for e in errs):
            if a == b:
                w.update(status="empty", rows=0); self.ok()
            else:
                self.penalize("unexpected empty multi-day window " + k); self.split(k, a, b, "empty multi-day window")
        else:
            with self.lock: self.errors += 1
            self.penalize("error: " + (errs[-1] if errs else "?"))
            if a != b and w["attempts"] >= 2:
                self.split(k, a, b, "repeated error"); return
            w.update(status="retry" if w["attempts"] < 5 else "failed", error=(errs[-1] if errs else "")[:300],
                     not_before=time.time() + 120)
        with self.lock: self.save()

    def split(self, k, a, b, why):
        with self.lock:
            self.state["windows"][k].update(status="split", reason=why)
            d = a
            while d <= b:
                self.state["windows"].setdefault(key(d, d), {"status": "pending", "parent": k}); d += dt.timedelta(days=1)
            self.save()

    def worker(self):
        while True:
            self.wait_backoff()
            k = self.next()
            if k is None:
                with self.lock:
                    busy = any(w["status"] in ("running", "pending", "retry") for w in self.state["windows"].values())
                if not busy: return
                time.sleep(5); continue
            self.run_one(k)

    def progress(self):
        with self.lock:
            ws = self.state["windows"].values()
            c = {}
            for w in ws: c[w["status"]] = c.get(w["status"], 0) + 1
            rows = sum(w.get("rows", 0) for w in ws if w["status"] == "done")
            now = time.time(); recent = [e for e in self.events if e[0] > now - 1800]
            span = max(60.0, now - recent[0][0]) if recent else None
            wph = len(recent) / span * 3600 if recent else 0.0
            rph = sum(e[1] for e in recent) / span * 3600 if recent else 0.0
            remaining = c.get("pending", 0) + c.get("retry", 0) + c.get("running", 0)
            doc = {"source": "San Antonio Legacy Permit Data Portal (exports only)", "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                   "pid": os.getpid(), "workers": self.workers, "windows": c, "done": c.get("done", 0) + c.get("empty", 0),
                   "failed": c.get("failed", 0), "remaining": remaining, "rows_captured": rows,
                   "rate_windows_per_hour": round(wph, 1), "rate_rows_per_hour": int(rph),
                   "eta_hours": round(remaining / wph, 2) if wph else None,
                   "refusals": self.refusals, "errors": self.errors, "backoff_s": self.backoff,
                   "backoff_until": dt.datetime.fromtimestamp(self.backoff_until, dt.timezone.utc).isoformat() if self.backoff else None,
                   "elapsed_hours": round((now - self.started) / 3600, 2), "complete": remaining == 0}
        tmp = os.path.join(self.root, "progress.json.tmp"); json.dump(doc, open(tmp, "w"), indent=1)
        os.replace(tmp, os.path.join(self.root, "progress.json"))
        return doc

    def run(self):
        with self.lock:
            for w in self.state["windows"].values():
                if w["status"] == "running": w["status"] = "pending"
            self.save()
        ts = [threading.Thread(target=self.worker, daemon=True) for _ in range(self.workers)]
        for t in ts: t.start()
        while any(t.is_alive() for t in ts):
            self.progress(); time.sleep(60)
        self.progress()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True); ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--start", default="1998-01-01"); ap.add_argument("--end", default="2021-12-31")
    ap.add_argument("--boundary-after", default="2020-11-29")
    a = ap.parse_args()
    root = os.path.expanduser(a.root); os.makedirs(root, exist_ok=True)
    Runner(root, a.workers, dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end),
           dt.date.fromisoformat(a.boundary_after)).run()


if __name__ == "__main__":
    main()
