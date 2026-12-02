"""All-BCAD progress across every capture run (main, gap and share runs), every 60 s.

Reads (never writes) the shared receipts.jsonl incrementally: the distinct captured accounts
and the completions of the last 15 minutes, overall and per exit. Reads each run's
progress*.json for its pid, exit, workers, failures and latency. Writes progress-combined.json
(temp file + rename); the main run embeds it in progress.json as "bcad_total".

Usage: bcad_summary.py <data-dir> [--once]
"""
import collections, csv, glob, json, os, sys, time

D = sys.argv[1]
TOTAL = sum(1 for _ in open(os.path.join(D, "account-list", "accounts.csv"))) - 1
GAP_IDS = set(open(os.path.join(D, "account-list", "in-list-not-published.txt")).read().split())
pos, captured, recent = 0, set(), collections.deque()  # (at, exit)


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def tick():
    global pos
    path = os.path.join(D, "receipts.jsonl")
    with open(path, "rb") as f:
        f.seek(pos)
        buf = f.read()
    cut = buf.rfind(b"\n")
    if cut >= 0:
        pos += cut + 1
        for line in buf[:cut + 1].splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("status") == "captured":
                captured.add(r["request_identifier"])
                if "at" in r:
                    recent.append((r["at"], r.get("exit", "direct")))
    now = time.time()
    while recent and recent[0][0] < now - 900:
        recent.popleft()
    window = 900
    rate = int(len(recent) / window * 3600)
    per_exit = {k: int(v / window * 3600) for k, v in collections.Counter(e for _, e in recent).items()}
    runs, failed = {}, 0
    for f in sorted(glob.glob(os.path.join(D, "progress*.json"))):
        name = os.path.basename(f)
        if name == "progress-combined.json":
            continue
        try:
            p = json.load(open(f))
        except Exception:
            continue
        alive = pid_alive(p.get("pid", 0))
        failed += (p.get("failed") or 0) if alive else 0
        lat = p.get("latency") or {}
        runs[name] = {"pid": p.get("pid"), "alive": alive, "tag": p.get("tag"), "exit": p.get("route"),
                      "workers": p.get("workers"), "rate_per_hour_15min": p.get("rate_per_hour_15min"),
                      "remaining_own_list": p.get("remaining"), "failed": p.get("failed"),
                      "p50_s": lat.get("p50_s"), "answers": lat.get("answers"), "updated_at": p.get("updated_at"),
                      "last_change": ((p.get("adaptive") or {}).get("last_change") or {}).get("reason")}
    remaining = TOTAL - len(captured)
    gap_left = len(GAP_IDS - captured)
    doc = {"accounts_total": TOTAL, "captured": len(captured), "remaining": remaining,
           "failed_open": failed, "rate_per_hour_15min": rate, "rate_per_hour_by_exit_15min": per_exit,
           "eta_hours": round(remaining / rate, 1) if rate else None,
           "eta_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + remaining / rate * 3600)) if rate else None,
           "gap_total": len(GAP_IDS), "gap_remaining": gap_left,
           "runs": runs, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))}
    tmp = os.path.join(D, f"progress-combined.json.{os.getpid()}.tmp")
    json.dump(doc, open(tmp, "w"), indent=1)
    os.replace(tmp, os.path.join(D, "progress-combined.json"))
    return doc


if __name__ == "__main__":
    while True:
        d = tick()
        if "--once" in sys.argv:
            print(json.dumps({k: d[k] for k in ("accounts_total", "captured", "remaining", "rate_per_hour_15min",
                                                 "rate_per_hour_by_exit_15min", "eta_hours", "gap_remaining")}))
            break
        time.sleep(60)
