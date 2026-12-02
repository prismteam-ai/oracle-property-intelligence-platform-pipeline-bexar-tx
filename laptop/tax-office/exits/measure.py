"""measure.py <run-id> <minutes>: wait until progress.json for run-id covers <minutes>, print a summary line."""
import json, sys, time, calendar
run, mins = sys.argv[1], float(sys.argv[2])
P = "/Users/utkuozdil/bexar-data/tax-office/progress.json"
ts = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
while True:
    try:
        d = json.load(open(P))
        if d.get("run_id") == run and ts(d["updated_at"]) - ts(d["started_at"]) >= mins * 60 - 5:
            break
    except (OSError, ValueError, KeyError):
        pass
    time.sleep(5)
tr = d["this_run"]
print(f"{run} {d['started_at']}..{d['updated_at']} total/h={d['rate_per_hour_run']} p50/p95={d['latency_s_10min']} "
      f"done={tr['done']} refusals={tr['tax_office_refusals']} 429={tr['http_429']} proxy_err={tr['proxy_errors']} "
      f"connect_retries={tr.get('proxy_connect_retries')} other={tr['other_errors']} active={d['exits_active']} out={d['exits_out_proxy_error']}")
for n, e in d["exits"].items():
    print(f"   {n:7} {e['exit_ip']:16} w={e['workers']:>2} {e['state']:16} rate/h={e['rate_per_hour_run']:>6} p50/p95={e['latency_s_10min']} "
          f"ref={e['tax_office_refusals']} perr={e['proxy_errors']} retries={e.get('proxy_connect_retries')} other={e['other_errors']}")
for ev in d.get("events", [])[-6:]:
    print("   event", ev)
