"""Probe candidate BCAD prop_ids (not in the account list) with the collector's own lookup.

Usage: probe_missing.py <ids.txt> <out.jsonl> [workers=24] [--no-2027]
Resumable: ids already in out.jsonl are skipped. With --no-2027 a 500 for 2026 is recorded as is.
Real/Mobile Home hits with a 2026 roll also carry "row": the accounts.csv row built from the detail.
Per id: property-detail-data Year=2026 through capture_http.Client (one keep-alive HTTPS connection
per worker, the collector's headers). 200 with a body -> hit (type, situs, roll years); 204 -> retired
or no record; 500 -> no 2026 roll, so Year=2027 is tried as the collector does. Any 403/429 or a
non-JSON 200 (challenge page) stops the whole run at once.
"""
import json, os, sys, threading, time, queue, collections

sys.path.insert(0, "/home/user/bexar-bcad/bin")
sys.path.insert(1, os.path.dirname(os.path.abspath(__file__)))
from capture_http import Client, B  # noqa: E402
from row_from_detail import row  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
NO_2027 = "--no-2027" in sys.argv
ids, out = open(args[0]).read().split(), args[1]
workers = int(args[2]) if len(args) > 2 else 24
if os.path.exists(out):
    done = set()
    for l in open(out):
        try:
            done.add(json.loads(l)["prop_id"])
        except ValueError:
            pass  # a line cut off by a crash; that id is probed again
    ids = [i for i in ids if i not in done]
q = queue.Queue()
for i in ids:
    q.put(i)
stop = threading.Event()
lock = threading.Lock()
counts = collections.Counter()
fh = open(out, "a")
URL = B + "property-detail-data"


def lookup(c, rid, year):
    st, body, _ = c.get(URL, {"PropertyId": [rid], "Year": [str(year)]})
    if st in (403, 429):
        raise SystemExit(f"refusal {st}")
    if st == 200 and body.strip():
        try:
            return st, json.loads(body)
        except ValueError:
            raise SystemExit("non-JSON 200 (challenge page?)")
    return st, None


def one(c, rid):
    last = "5xx"
    for attempt in range(3):
        try:
            st, d = lookup(c, rid, 2026)
            if st == 500 and not NO_2027:
                st27, d27 = lookup(c, rid, 2027)
                return {"prop_id": rid, "status_2026": 500, "status_2027": st27, **(summary(d27) if d27 else {})}
            if st in (502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            return {"prop_id": rid, "status_2026": st, **(summary(d) if d else {})}
        except SystemExit:
            raise
        except Exception as e:  # Transient (reset/timeout): retry
            last = str(e)[-120:]
            time.sleep(5)
    return {"prop_id": rid, "status_2026": "error", "error": last}


def summary(d):
    loc = d.get("Location") or {}
    years = sorted({int(x["Year"]) for x in d.get("RollHistory") or [] if x.get("Year")})
    ptype = (d.get("PropertyTypeCode") or {})
    return {"hit": True, "type_code": ptype.get("Code"), "type": ptype.get("Description"),
            "geo_id": d.get("GeoId"), "roll_years": years, "has_2026": 2026 in years,
            "situs": " ".join((loc.get("FullAddress") or "").split()) or None,
            **({"row": row(d)} if ptype.get("Code") in ("R", "MH") and 2026 in years else {})}


def worker():
    c = Client(None, "direct")
    while not stop.is_set():
        try:
            rid = q.get_nowait()
        except queue.Empty:
            break
        try:
            rec = one(c, rid)
        except SystemExit as e:
            with lock:
                counts["STOPPED:" + str(e)] += 1
            stop.set()
            break
        rec["at"] = round(time.time(), 1)
        with lock:
            fh.write(json.dumps(rec) + "\n"); fh.flush()
            counts[rec.get("type_code") if rec.get("hit") else str(rec["status_2026"])] += 1
    c.close()


t0 = time.time()
ts = [threading.Thread(target=worker) for _ in range(workers)]
[t.start() for t in ts]
[t.join() for t in ts]
el = time.time() - t0
n = sum(v for k, v in counts.items() if not k.startswith("STOPPED"))
print(json.dumps({"probed": n, "seconds": round(el, 1), "ids_per_hour": round(n / el * 3600) if el else None,
                  "counts": dict(counts), "stopped": stop.is_set()}))
sys.exit(3 if stop.is_set() else 0)
