"""Report capture_http.py worker trials: accounts/h (receipt times after a 60 s ramp-up),
per-call latency p50/p95 and answer counts (429, 403, resets, empty bodies, timeouts) from
each trial's final progress snapshot, and refusals logged in backoff.jsonl.

Usage: trial_report_http.py <data-dir>   (reads trials-http.log, trial-http-<name>.json)
"""
import datetime, json, os, sys

d = sys.argv[1]
win = {}
for line in open(os.path.join(d, "trials-http.log")):
    p = line.split()
    if len(p) == 3:
        win.setdefault(p[0], {})[p[1]] = int(p[2])
rec = [json.loads(l) for l in open(os.path.join(d, "receipts.jsonl"))]
rec = [r for r in rec if "at" in r]
bo = [json.loads(l) for l in open(os.path.join(d, "backoff.jsonl"))]
ts = lambda s: datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
out = {}
for name, w in win.items():
    if "end" not in w:
        continue
    a, b = w["start"] + 60, w["end"]
    rs = [r for r in rec if a <= r["at"] <= b]
    snap = json.load(open(os.path.join(d, f"trial-http-{name}.json")))
    evs = [x for x in bo if "at" in x and w["start"] <= ts(x["at"]) <= w["end"]]
    lat = snap.get("latency", {})
    ans = lat.get("answers", {})
    out[name] = {"workers": snap.get("workers"), "minutes": round((w["end"] - w["start"]) / 60, 1),
                 "accounts_per_hour": int(len(rs) / max(1, b - a) * 3600), "accounts": len(rs),
                 "calls_per_account": round(sum(r["calls"] for r in rs) / max(1, len(rs)), 2),
                 "p50_s": lat.get("p50_s"), "p95_s": lat.get("p95_s"), "mean_s": lat.get("mean_s"),
                 "http_429": ans.get("429", 0), "http_403": ans.get("403", 0), "resets": ans.get("reset", 0),
                 "refused": ans.get("refused", 0), "timeouts": ans.get("timeout", 0),
                 "empty_204": ans.get("204", 0), "http_500": ans.get("500", 0),
                 "refusals_logged": sum(1 for x in evs if x.get("refusal")),
                 "backoffs": sum(1 for x in evs if "kind" in x), "stops": [x for x in evs if "stop" in x or "stepdown" in x]}
base = out.get("W32", {}).get("p50_s")
rate32 = out.get("W32", {}).get("accounts_per_hour")
for v in out.values():
    v["p50_vs_32"] = round(v["p50_s"] / base, 2) if base and v.get("p50_s") else None
    v["rate_vs_32"] = round(v["accounts_per_hour"] / rate32, 2) if rate32 else None
print(json.dumps(out, indent=1))
