"""Run capture_http.py full at N workers, stop it once every account is settled, report stats.

capture_http.py keeps running after the queue drains, so progress.json's rate counts idle
time on a 300-account sample; this measures start -> last receipt instead.
"""
import calendar, json, os, signal, subprocess, sys, time

n, out = int(sys.argv[1]), sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
t0 = time.time()
p = subprocess.Popen([sys.executable, "-I", os.path.join(here, "capture_http.py"), "full",
                      os.path.join(here, "bcad-sample.csv"), out, "--mode", "light", "--parallel-years",
                      "--workers", str(n)], stdout=open(out + ".log", "w"), stderr=subprocess.STDOUT)
total = 300


def lines(f):
    try:
        return [json.loads(l) for l in open(os.path.join(out, f)) if l.strip()]
    except FileNotFoundError:
        return []


while p.poll() is None:
    time.sleep(2)
    if len(lines("receipts.jsonl")) + len(lines("failed.jsonl")) >= total:
        time.sleep(3)
        p.send_signal(signal.SIGTERM)
        p.wait(60)
        break
r, f = lines("receipts.jsonl"), lines("failed.jsonl")
prog = json.load(open(os.path.join(out, "progress.json")))
start = max(t0, calendar.timegm(time.strptime(prog["started_at"], "%Y-%m-%dT%H:%M:%SZ")))
el = max(x["at"] for x in r) - start
lat = prog["latency"]
print(json.dumps({"workers": n, "captured": len(r), "failed": len(f), "elapsed_s": round(el, 1),
                  "accounts_per_h": round(len(r) / el * 3600), "calls": prog["calls"],
                  "p50_s": lat["p50_s"], "p95_s": lat["p95_s"], "answers": lat["answers"],
                  "refusals_10min": prog["refusals_10min"], "stepdowns": prog["stepdowns"],
                  "latency_other": {k: v for k, v in lat.items() if k not in ("p50_s", "p95_s", "answers")}}))
