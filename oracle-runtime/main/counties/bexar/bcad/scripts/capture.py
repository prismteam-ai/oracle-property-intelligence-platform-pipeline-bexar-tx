"""BCAD HGO sample capture through Elephant CLI 2 `prepare` (multi-request flows).

HGO answers HTTP 500 for a year an account did not exist in and 204 for a retired id;
`prepare` aborts the whole parcel on any non-2xx. So per account:
  1. probe flow: detail Year=2026 + deed history; on failure retry with Year=2027
     (2027-only accounts). A failure of both is recorded as not-capturable (no retry).
  2. full flow: detail for every year of 2021-2026 the account's RollHistory lists (plus
     the probe's current year) + deed history. property-taxing-jurisdiction-and-rate is
     not requested: it duplicates the detail's TaxingJurisdictions (759/759 rows).
Readiness: each detail response has PropertyId == id and Values.Year == year and a
non-empty RollHistory; deeds is a list. Accounts run in parallel (WORKERS env, default 1;
measured safe: 32 on one egress).

Usage: [WORKERS=32] capture.py <published_seed.csv> <seed-props-dir> <out-dir> <cli>
"""
import concurrent.futures, csv, hashlib, json, os, subprocess, sys, tempfile, time, zipfile

B = "https://hgo.harrisgovern.com/bexar/api/property/property-details/"
YEARS = range(2021, 2027)


def detail(y):
    return {"key": f"detail_{y}", "request": {"method": "GET", "url": B + "property-detail-data",
            "multiValueQueryString": {"PropertyId": ["{{=it.request_identifier}}"], "Year": [str(y)]}}}


DEEDS = {"key": "deeds", "request": {"method": "GET", "url": B + "property-deed-history",
         "multiValueQueryString": {"propertyId": ["{{=it.request_identifier}}"]}}}


def prepare(cli, seed_zip, flow, out_zip, work):
    fp = os.path.join(work, "flow.json")
    json.dump({"requests": flow}, open(fp, "w"))
    t = time.time()
    p = subprocess.run([cli, "--json", "prepare", seed_zip, "--output-zip", out_zip,
                        "--multi-request-flow-file", fp], capture_output=True, text=True)
    return p.returncode, round(time.time() - t, 2), (p.stdout + p.stderr)[-400:]


def payload(out_zip, rid):
    with zipfile.ZipFile(out_zip) as z:
        return json.loads(z.read(f"{rid}.json"))


def ready(doc, rid, years):
    for y in years:
        r = (doc.get(f"detail_{y}") or {}).get("response") or {}
        if str(r.get("PropertyId")) != rid or (r.get("Values") or {}).get("Year") != y or not r.get("RollHistory"):
            return False, f"detail_{y} not ready"
    if not isinstance((doc.get("deeds") or {}).get("response"), list):
        return False, "deeds not a list"
    return True, ""


def main(seed_csv, props, out, cli):
    os.makedirs(out, exist_ok=True)
    rows = list(csv.DictReader(open(seed_csv)))
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("WORKERS", "1"))) as ex:
        receipts = list(ex.map(lambda r: one(r, props, out, cli), rows))
    json.dump(receipts, open(os.path.join(out, "receipts.json"), "w"), indent=1)
    wall = time.time() - t0
    print(json.dumps({"accounts": len(rows), "wall_s": round(wall, 1),
                      "accounts_per_hour": int(len(rows) / wall * 3600) if wall else None,
                      "workers": int(os.environ.get("WORKERS", "1"))}))


def one(row, props, out, cli):
    if True:
        rid = row["request_identifier"]
        work = tempfile.mkdtemp(prefix=f"bcad-{rid}-")
        seed_zip = os.path.join(work, "seed.zip")
        with zipfile.ZipFile(seed_zip, "w") as z:
            for f in ("parcel.json", "address.json"):
                z.write(os.path.join(props, rid, f), f)
        rec = {"request_identifier": rid, "case": row["case"], "calls": []}
        final = os.path.join(out, f"{rid}.zip")
        if os.path.exists(final):
            doc = payload(final, rid)
            years = sorted(int(k[7:]) for k in doc if k.startswith("detail_"))
            ok, why = ready(doc, rid, years)
            rec.update(status=("captured" if ok else f"not ready: {why}") + " (reused)", years=years,
                       current_year=max(years), bytes=os.path.getsize(final),
                       sha256=hashlib.sha256(open(final, "rb").read()).hexdigest())
            print(rid, rec["status"], years, flush=True)
            return rec
        probe = os.path.join(work, "probe.zip")
        current = None
        for y in (2026, 2027):
            code, secs, msg = prepare(cli, seed_zip, [detail(y), DEEDS], probe, work)
            rec["calls"].append({"flow": f"probe_{y}", "exit": code, "seconds": secs, "tail": msg if code else ""})
            if code == 0:
                r = (payload(probe, rid).get(f"detail_{y}") or {}).get("response")
                if isinstance(r, dict) and str(r.get("PropertyId")) == rid and r.get("RollHistory"):
                    current = y
                    break
                rec["calls"][-1]["tail"] = "2xx without a detail body (HTTP 204 retired id)"
        if current is None:
            rec["status"] = "not-capturable (no detail body for 2026 or 2027: HTTP 500, or 204 for a retired id)"
            print(rid, rec["status"], flush=True)
            return rec
        doc = payload(probe, rid)
        hist = {h["Year"] for h in doc[f"detail_{current}"]["response"]["RollHistory"]}
        years = sorted(({y for y in YEARS if y in hist} | {current}))
        flow = [detail(y) for y in years] + [DEEDS]
        code, secs, msg = prepare(cli, seed_zip, flow, final, work)
        rec["calls"].append({"flow": "full", "years": years, "exit": code, "seconds": secs, "tail": msg if code else ""})
        if code != 0:
            rec["status"] = "full flow failed"
            print(rid, rec["status"], msg, flush=True)
            return rec
        ok, why = ready(payload(final, rid), rid, years)
        rec.update(status="captured" if ok else f"not ready: {why}", current_year=current, years=years,
                   bytes=os.path.getsize(final), sha256=hashlib.sha256(open(final, "rb").read()).hexdigest())
        print(rid, rec["status"], years, rec["bytes"], flush=True)
        return rec


if __name__ == "__main__":
    main(*sys.argv[1:5])
