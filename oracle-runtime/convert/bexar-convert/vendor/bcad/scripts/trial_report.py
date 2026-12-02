"""Compare capture setups from trials.log, receipts.jsonl and backoff.jsonl.

trials.log lines: "<name> start <epoch>" / "<name> end <epoch>". For each trial: accounts
per hour over the window after a 60 s ramp-up (completions by receipt time), and per exit
the accounts, mean seconds per call and refusals/back-offs.

Usage: trial_report.py <data-dir>
"""
import collections, datetime, json, os, sys

d = sys.argv[1]
win = {}
for line in open(os.path.join(d, "trials.log")):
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
    a, b = w["start"] + 60, w["start"] + 600  # steady part of the 10-minute window
    rs = [r for r in rec if a <= r["at"] <= b]
    ex = collections.defaultdict(lambda: {"accounts": 0, "calls": 0, "seconds": 0.0})
    for r in rs:
        e = ex[r["exit"]]
        e["accounts"] += 1
        e["calls"] += r["calls"]
        e["seconds"] += sum(f.get("seconds", 0) for f in r["flows"])
    evs = [x for x in bo if "at" in x and w["start"] <= ts(x["at"]) <= w["end"]]
    per = {}
    for k, e in sorted(ex.items()):
        per[k] = {"accounts": e["accounts"], "accounts_per_hour": int(e["accounts"] / (b - a) * 3600),
                  "s_per_call": round(e["seconds"] / e["calls"], 3) if e["calls"] else None,
                  "refusals": sum(1 for x in evs if x.get("exit") == k and x.get("refusal")),
                  "backoffs": sum(1 for x in evs if x.get("exit") == k and "kind" in x)}
    out[name] = {"accounts_per_hour": int(len(rs) / (b - a) * 3600), "accounts": len(rs),
                 "dropped": [x for x in evs if "dropped" in x or "fallback" in x], "exits": per}
base = next((v["accounts_per_hour"] for k, v in out.items() if k.startswith("A")), None)
for k, v in out.items():
    v["vs_baseline"] = round(v["accounts_per_hour"] / base, 2) if base else None
print(json.dumps(out, indent=1))
