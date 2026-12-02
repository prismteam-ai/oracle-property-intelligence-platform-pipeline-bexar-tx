#!/usr/bin/env python3
"""Build the TX/bexar County archive and its tables locally, then STOP (dry run; no upload, PR, IPNS or Persist).

  merge (merge_county_group.py) -> validate group (live lexicon) -> hash (packed) -> validate CAR (six checks)
  -> export-tables with the County entry written to a LOCAL copy of counties/TX/bexar.json -> READY.json

Refuses to run when the live Atlas County entry is no longer the published archive the kept properties were
rebuilt from (they would drop a newer publication).

Usage: finalize_county.py --out <dir> --published <rebuilt-dir> --keep <keep.json> --gap <gap-ids.txt>
"""
import argparse, base64, csv, json, os, shutil, subprocess, sys, time

HOME = os.path.expanduser("~")
CLI = os.path.join(HOME, "bexar-data", "bin", "elephant-cli")
WORK = os.path.join(HOME, "bexar-data", "converted", "_work")
LIVE = os.path.join(WORK, "schema-cache-live", "finalize-county")
PINNED = os.path.join(WORK, "schema-cache-pinned")
HERE = os.path.dirname(os.path.abspath(__file__))
PUBLISHED_ROOT = "baguqeerapnsnr5xcjlhcjrwe7bqrt43fjav46ctium4edxn3f3leemcttc6q"
COUNTY, STATE, FIPS, GROUP = "bexar", "TX", "48029", "county"


def log(m):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), m, flush=True)


def cli(args, out_json=None):
    if not os.path.isdir(LIVE):
        shutil.copytree(PINNED, LIVE)
        for f in os.listdir(LIVE):
            os.chmod(os.path.join(LIVE, f), 0o644)
    env = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": LIVE, "TOKIO_WORKER_THREADS": str(os.cpu_count() or 4)}
    env.pop("ELEPHANT_OFFLINE", None)
    delay = 30
    for attempt in range(9):
        t = time.time()
        p = subprocess.run([CLI, "--json"] + args, capture_output=True, text=True, env=env)
        try:
            doc = json.loads(p.stdout) if p.stdout.strip() else None
        except ValueError:
            doc = None
        if p.returncode != 0 and "Failed to load schema manifest" in (p.stderr + p.stdout) and attempt < 8:
            log(f"lexicon unreachable, retry in {delay} s"); time.sleep(delay); delay = min(600, delay * 2); continue
        if out_json:
            json.dump(doc, open(out_json, "w"), indent=1)
        return p.returncode, doc, p.stderr[-2000:], round(time.time() - t, 1)


def rows(p):
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


def main():
    ap = argparse.ArgumentParser()
    for k in ("--out", "--published", "--keep", "--gap"):
        ap.add_argument(k, required=True)
    ap.add_argument("--merge", default="merge_county_group.py", help="merge script in publish/ (merge_full_county.py: PR #2)")
    ap.add_argument("--merge-args", default="", help="extra arguments for the merge script, e.g. --consume")
    a = ap.parse_args()
    out = a.out
    os.makedirs(out, exist_ok=True)
    for f in ("READY.json", "FAILED.json"):
        if os.path.exists(os.path.join(out, f)):
            os.remove(os.path.join(out, f))
    rep = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "layout": "packed", "group": GROUP, "steps": {}}

    def fail(step, why):
        rep.update(failed_step=step, reason=why)
        json.dump(rep, open(os.path.join(out, "FAILED.json"), "w"), indent=1)
        log(f"FAILED at {step}: {why}"); sys.exit(1)

    page = os.path.join(out, "atlas", "counties", STATE, f"{COUNTY}.json")
    os.makedirs(os.path.dirname(page), exist_ok=True)
    for i in range(5):
        p = subprocess.run(["gh", "api", f"repos/elephant-xyz/atlas/contents/counties/{STATE}/{COUNTY}.json", "--jq", ".content"],
                           capture_output=True, text=True)
        if p.returncode == 0:
            break
        time.sleep(20)
    else:
        fail("atlas_page", p.stderr[-300:])
    open(page + ".orig", "wb").write(base64.b64decode(p.stdout))
    live = json.load(open(page + ".orig"))["groups"][GROUP]["cid"]
    if live != PUBLISHED_ROOT:
        fail("published_source", f"Atlas County entry is {live}, the kept properties were rebuilt from {PUBLISHED_ROOT}")
    log("merge")
    g = os.path.join(out, "group")
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, a.merge), a.published, a.keep, a.gap, g,
                        os.path.join(out, "merge-report.json")] + a.merge_args.split(), capture_output=True, text=True)
    if p.returncode != 0:
        fail("merge", p.stderr[-1000:])
    rep["steps"]["merge"] = {k: v for k, v in json.load(open(os.path.join(out, "merge-report.json"))).items() if k != "gap_not_added"}
    log("validate group")
    code, doc, err, s = cli(["validate", g, "--output-csv", os.path.join(out, "group-errors.csv")])
    n = len(rows(os.path.join(out, "group-errors.csv")))
    rep["steps"]["validate_group"] = {"exit": code, "seconds": s, "error_rows": n, "properties": (doc or {}).get("properties"),
                                      "data_groups": (doc or {}).get("data_groups")}
    if code != 0 or n:
        fail("validate_group", f"exit {code}, {n} error rows")
    log("hash")
    car = os.path.join(out, f"{COUNTY}-{GROUP}.car")
    shutil.rmtree(os.path.join(out, "hashed"), ignore_errors=True)
    code, doc, err, s = cli(["hash", g, "--output-zip", os.path.join(out, "hashed"), "--output-csv", os.path.join(out, "hash.csv"),
                             "--output-car", car], os.path.join(out, "hash.json"))
    c = (doc or {}).get("car") or {}
    rep["steps"]["hash"] = {"exit": code, "seconds": s, "root": c.get("root"), "blocks": c.get("blocks"),
                            "car_bytes": os.path.getsize(car) if os.path.exists(car) else None,
                            **{k: (doc or {}).get(k) for k in ("properties", "succeeded", "packed", "not_packed")}}
    if code != 0 or not c.get("root"):
        fail("hash", err[-1000:])
    log("validate car")
    code, doc, err, s = cli(["validate", car, "--output-csv", os.path.join(out, "car-errors.csv")], os.path.join(out, "car-validate.json"))
    rep["steps"]["validate_car"] = {"exit": code, "seconds": s, "valid": (doc or {}).get("valid"), "checks": (doc or {}).get("errors"),
                                    "blocks": (doc or {}).get("blocks"), "properties": (doc or {}).get("properties")}
    if code != 0 or (doc or {}).get("valid") is not True:
        fail("validate_car", err[-500:])
    log("export-tables")
    shutil.copy(page + ".orig", page)
    shutil.rmtree(os.path.join(out, "tables"), ignore_errors=True)
    code, doc, err, s = cli(["export-tables", car, "--output", os.path.join(out, "tables"), "--output-json",
                             os.path.join(out, "tables-export.json"), "--atlas-page", page, "--county", COUNTY,
                             "--state", STATE, "--fips", FIPS])
    if code != 0:
        fail("export_tables", err[-1000:])
    exp = json.load(open(os.path.join(out, "tables-export.json")))
    before, after = json.load(open(page + ".orig")), json.load(open(page))
    rep["steps"]["export_tables"] = {"seconds": s, "root": exp.get("root"), "parts": exp.get("parts"),
                                     "tables": {k: v.get("rows") for k, v in (exp.get("tables") or {}).items()}}
    rep["atlas_page"] = {"entry": after["groups"][GROUP], "previous_entry": before["groups"][GROUP],
                         "other_groups_unchanged": {k: v for k, v in after["groups"].items() if k != GROUP}
                         == {k: v for k, v in before["groups"].items() if k != GROUP}}
    rep["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(rep, open(os.path.join(out, "READY.json"), "w"), indent=1)
    log("READY " + json.dumps({"root": c.get("root"), "tables": exp.get("root")}))


if __name__ == "__main__":
    main()
