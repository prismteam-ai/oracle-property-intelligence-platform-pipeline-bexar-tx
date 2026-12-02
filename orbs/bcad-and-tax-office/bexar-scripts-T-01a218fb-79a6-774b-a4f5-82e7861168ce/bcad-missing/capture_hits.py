"""Build hits.csv from the probe's Real/Mobile Home 2026 rows and capture them with the collector
(capture_probe_found.py: capture_http.py full with the probe lookup as seed provenance; light mode, parallel years, 24 workers) into OUT; stop it once nothing remains.
Exit 0 when every hit has a zip or a failed line, 3 if the capture logged a 403/429."""
import csv, json, os, signal, subprocess, sys, time

OUT = sys.argv[1] if len(sys.argv) > 1 else "/home/user/workspace/bcad-missing"
COLS = ["request_identifier", "geo_id", "property_type", "situs", "neighborhood_code", "roll_years", "seed_year"]
rows = {}
for l in open(f"{OUT}/probe-results.jsonl"):
    try:
        r = json.loads(l)
    except ValueError:
        continue
    if r.get("row"):
        rows[r["prop_id"]] = r["row"]
with open(f"{OUT}/hits.csv", "w", newline="") as f:
    w = csv.DictWriter(f, COLS)
    w.writeheader()
    w.writerows(rows[k] for k in sorted(rows, key=int))
print(f"hits.csv: {len(rows)} Real/Mobile Home accounts with 2026", flush=True)
p = subprocess.Popen([sys.executable, "-I", "/home/user/bexar-bcad/missing/capture_probe_found.py", "full", f"{OUT}/hits.csv", OUT,
                      "--mode", "light", "--parallel-years", "--workers", "24"])
while p.poll() is None:
    time.sleep(10)
    try:
        prog = json.load(open(f"{OUT}/progress.json"))
    except (OSError, ValueError):
        continue
    if prog.get("remaining") == 0:
        p.send_signal(signal.SIGTERM)
        p.wait(120)
refused = 0
if os.path.exists(f"{OUT}/backoff.jsonl"):
    refused = sum(1 for l in open(f"{OUT}/backoff.jsonl") if " 403 " in l or " 429 " in l or "error 403" in l or "error 429" in l)
print(f"capture finished, 403/429 lines in backoff: {refused}", flush=True)
sys.exit(3 if refused else 0)
