"""Accounts per hour for a time window, total and per exit, from receipts.jsonl, plus the
back-off/adaptive events of that window. Usage: window_report.py <data-dir> <start-epoch> <end-epoch>"""
import collections, datetime, json, os, sys

d, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
rs = [json.loads(l) for l in open(os.path.join(d, "receipts.jsonl"))]
rs = [r for r in rs if "at" in r and a <= r["at"] <= b]
ex = collections.Counter(r.get("exit", "direct") for r in rs)
ts = lambda s: datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
ev = [json.loads(l) for l in open(os.path.join(d, "backoff.jsonl"))]
ev = [e for e in ev if "at" in e and a <= ts(e["at"]) <= b]
h = (b - a) / 3600
print(json.dumps({"minutes": round((b - a) / 60, 1), "accounts": len(rs), "accounts_per_hour": int(len(rs) / h),
                  "calls_per_account": round(sum(r["calls"] for r in rs) / max(1, len(rs)), 2),
                  "per_exit_per_hour": {k: int(v / h) for k, v in ex.items()},
                  "errors_logged": collections.Counter(e.get("kind") for e in ev if "kind" in e),
                  "refusals_logged": sum(1 for e in ev if e.get("refusal")),
                  "adaptive": [e["adaptive"] for e in ev if "adaptive" in e]}, indent=1))
