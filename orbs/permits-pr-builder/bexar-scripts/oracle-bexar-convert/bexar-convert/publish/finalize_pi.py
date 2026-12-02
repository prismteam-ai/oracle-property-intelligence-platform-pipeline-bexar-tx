#!/usr/bin/env python3
"""Build the final TX/bexar Property Improvement archive and its tables, then STOP.

Local only: merge -> validate group -> hash (packed) -> validate CAR -> export-tables with the
Atlas page entry written to a LOCAL copy of counties/TX/bexar.json. Nothing is uploaded, no PR
is opened, no IPNS or Persist change is made. Stage 2+ commands are in docs/permits-publish.md.

Usage
  finalize_pi.py --out <dir> --published <rebuilt-dir> <track>=<props-dir> [...]
                 [--atlas-page-from github|<file>] [--drop-published <file>] [--drop-published-permits <file>]
Writes <out>/: group/ (one ZIP per property), merge-report.json, group-errors.csv,
  hashed/, hash.csv, bexar-property_improvement.car, car-errors.csv, car-validate.json,
  tables/, tables-export.json, atlas/counties/TX/bexar.json (+ .orig), READY.json
  (or FAILED.json). Exit 0 only when every check is clean.
"""
import argparse, csv, json, os, re, shutil, subprocess, sys, time

HOME = os.path.expanduser("~")
CLI = os.path.join(HOME, "bexar-data", "bin", "elephant-cli")
CLI_BUILD = "94db3af645d575a43462f3249978415585a271f0"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lexicon_pin  # noqa: E402  (BEXAR_SCHEMA_CACHE: the lexicon version; merge_pi.py reads the same one)

PINNED = lexicon_pin.CACHE
LIVE = os.path.join(lexicon_pin.WORK, "schema-cache-live", "finalize-" + lexicon_pin.MANIFEST_SHA256[:12])
NET_RE = re.compile(r"Failed to load schema manifest|Elephant Network|Failed to (fetch|load|download|get) schema"
                    r"|error sending request|http status: ?5\d\d|connection (refused|reset|closed)|timed out|dns error", re.I)
COUNTY, STATE, FIPS, GROUP = "bexar", "TX", "48029", "property_improvement"


def log(msg):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), msg, flush=True)


def cli(args, out_json=None):
    """Run the CLI (one thread per runtime pool is not forced here: this is a single job), with
    a live schema cache; a lexicon network failure is retried 30 s .. 600 s, 8 times."""
    if not os.path.isdir(LIVE):
        shutil.copytree(PINNED, LIVE)
        for f in os.listdir(LIVE):
            os.chmod(os.path.join(LIVE, f), 0o644)
    env = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": LIVE, "TOKIO_WORKER_THREADS": "4"}
    env.pop("ELEPHANT_OFFLINE", None)
    delay = 30
    for attempt in range(9):
        t = time.time()
        p = subprocess.run([CLI, "--json"] + args, capture_output=True, text=True, env=env)
        doc = None
        try:
            doc = json.loads(p.stdout) if p.stdout.strip() else None
        except ValueError:
            pass
        text = (p.stderr or "") + (p.stdout or "")
        if p.returncode != 0 and NET_RE.search(text) and attempt < 8:
            log(f"lexicon unreachable ({args[0]}), retry in {delay} s: {text.strip()[-200:]}")
            time.sleep(delay)
            delay = min(600, delay * 2)
            continue
        if out_json:
            json.dump(doc, open(out_json, "w"), indent=1)
        return p.returncode, doc, p.stderr[-2000:], round(time.time() - t, 1)


def csv_rows(path):
    return list(csv.DictReader(open(path))) if os.path.exists(path) else []


def atlas_page(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if src == "github":
        p = subprocess.run(["gh", "api", f"repos/elephant-xyz/atlas/contents/counties/{STATE}/{COUNTY}.json",
                            "--jq", ".content"], capture_output=True, text=True, check=True)
        import base64
        open(dst, "wb").write(base64.b64decode(p.stdout))
    else:
        shutil.copy(src, dst)
    shutil.copy(dst, dst + ".orig")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--published", required=True)
    ap.add_argument("--atlas-page-from", default="github")
    ap.add_argument("--drop-published", help="file of parcel identifiers whose published properties are left out (merge_pi.py)")
    ap.add_argument("--drop-published-permits", help="file of '<parcel id>\\t<permit number>' published records to take off (merge_pi.py)")
    ap.add_argument("tracks", nargs="+")
    a = ap.parse_args()
    out = a.out
    os.makedirs(out, exist_ok=True)
    for f in ("READY.json", "FAILED.json"):
        if os.path.exists(os.path.join(out, f)):
            os.remove(os.path.join(out, f))
    rep = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cli": {"path": CLI, "build": CLI_BUILD},
           "layout": "packed", "county": COUNTY, "state": STATE, "fips": FIPS, "group": GROUP, "steps": {}}

    def fail(step, why):
        rep["failed_step"], rep["reason"] = step, why
        json.dump(rep, open(os.path.join(out, "FAILED.json"), "w"), indent=1)
        log(f"FAILED at {step}: {why}")
        sys.exit(1)

    # 0. the published set we append to must still be the live Atlas entry
    page = os.path.join(out, "atlas", "counties", STATE, f"{COUNTY}.json")
    atlas_page(a.atlas_page_from, page)
    src = json.load(open(os.path.join(a.published, "SOURCE.json")))
    live = (json.load(open(page))["groups"].get(GROUP) or {}).get("cid")
    rep["published_source"] = {**src, "live_atlas_entry_cid": live}
    rep["lexicon"] = {"schema_cache": PINNED, "manifest_sha256": lexicon_pin.MANIFEST_SHA256,
                      "seed": lexicon_pin.SEED, "property_improvement": lexicon_pin.PI}
    # a set re-keyed to a newer lexicon (published_from_group.py --rekey-from) matches by the root it was re-keyed from
    if live != (src.get("rekeyed_from") or {}).get("archive_root", src["archive_root"]):
        fail("published_source", f"Atlas {GROUP} entry is {live}, the rebuilt published set is {src['archive_root']}: "
                                  "rebuild it from the new tables first (rebuild_published_pi.py) or published permits would be dropped")
    # 1. merge
    log("merge")
    t = time.time()
    g = os.path.join(out, "group")
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "merge_pi.py"), a.published, g,
                        os.path.join(out, "merge-report.json")]
                       + ([f"--drop-published={os.path.abspath(a.drop_published)}"] if a.drop_published else [])
                       + ([f"--drop-published-permits={os.path.abspath(a.drop_published_permits)}"] if a.drop_published_permits else []) + a.tracks, capture_output=True, text=True)
    if p.returncode != 0:
        fail("merge", p.stderr[-1000:])
    rep["steps"]["merge"] = {"seconds": round(time.time() - t, 1),
                             "counts": json.load(open(os.path.join(out, "merge-report.json")))["counts"]}
    # 2. validate group (online, live lexicon)
    log("validate group")
    code, doc, err, s = cli(["validate", g, "--output-csv", os.path.join(out, "group-errors.csv")])
    rows = csv_rows(os.path.join(out, "group-errors.csv"))
    rep["steps"]["validate_group"] = {"exit": code, "seconds": s, "error_rows": len(rows),
                                      "summary": {k: v for k, v in (doc or {}).items() if not isinstance(v, (list, dict))}}
    if code != 0 or rows:
        fail("validate_group", f"exit {code}, {len(rows)} error rows; {err[-500:]}")
    # 3. hash (packed)
    log("hash")
    car = os.path.join(out, f"{COUNTY}-{GROUP}.car")
    for d in ("hashed",):
        shutil.rmtree(os.path.join(out, d), ignore_errors=True)
    code, doc, err, s = cli(["hash", g, "--output-zip", os.path.join(out, "hashed"), "--output-csv",
                             os.path.join(out, "hash.csv"), "--output-car", car], os.path.join(out, "hash.json"))
    rep["steps"]["hash"] = {"exit": code, "seconds": s, "car": car, "car_bytes": os.path.getsize(car) if os.path.exists(car) else None,
                            "root": ((doc or {}).get("car") or {}).get("root"), "blocks": ((doc or {}).get("car") or {}).get("blocks"),
                            **{k: v for k, v in (doc or {}).items() if k in ("properties", "succeeded", "data_groups", "packed", "not_packed")}}
    if not rep["steps"]["hash"]["root"]:
        fail("hash", "no archive root in the hash output")
    if code != 0:
        fail("hash", err[-1000:])
    # validate and hash run online: if the live lexicon changes during the run, the CLI keys the data groups by the
    # new manifest while the files carry the pinned keys. Every property must carry exactly the pinned Seed and PI.
    keys = {r["dataGroupCid"] for r in csv_rows(os.path.join(out, "hash.csv"))}
    if keys != {lexicon_pin.SEED, lexicon_pin.PI}:
        fail("hash", f"data-group keys {sorted(keys)} differ from the pinned lexicon {lexicon_pin.SEED}, {lexicon_pin.PI} "
                     "(the live lexicon manifest changed?)")
    # 4. validate CAR: integrity, root, index, graph, lexicon, orphans
    log("validate car")
    code, doc, err, s = cli(["validate", car, "--output-csv", os.path.join(out, "car-errors.csv")], os.path.join(out, "car-validate.json"))
    rows = csv_rows(os.path.join(out, "car-errors.csv"))
    rep["steps"]["validate_car"] = {"exit": code, "seconds": s, "error_rows": len(rows),
                                    "checks": (doc or {}).get("errors"), "blocks": (doc or {}).get("blocks"),
                                    "properties": (doc or {}).get("properties"), "valid": (doc or {}).get("valid")}
    if (doc or {}).get("valid") is not True:
        fail("validate_car", "CAR not valid")
    if code != 0 or rows:
        fail("validate_car", f"exit {code}, {len(rows)} error rows; {err[-500:]}")
    # 5. export tables + local Atlas page entry
    log("export-tables")
    shutil.copy(page + ".orig", page)
    shutil.rmtree(os.path.join(out, "tables"), ignore_errors=True)
    code, doc, err, s = cli(["export-tables", car, "--output", os.path.join(out, "tables"), "--output-json",
                             os.path.join(out, "tables-export.json"), "--atlas-page", page,
                             "--county", COUNTY, "--state", STATE, "--fips", FIPS])
    if code != 0:
        fail("export_tables", err[-1000:])
    exp = json.load(open(os.path.join(out, "tables-export.json")))
    before, after = json.load(open(page + ".orig")), json.load(open(page))
    entry = after["groups"].get(GROUP, {})
    rep["steps"]["export_tables"] = {"exit": code, "seconds": s,
                                     **{k: v for k, v in exp.items() if not isinstance(v, (list, dict))},
                                     "tables": {k: v.get("rows") if isinstance(v, dict) else v for k, v in (exp.get("tables") or {}).items()}}
    rep["atlas_page"] = {"path": page, "entry": entry, "previous_entry": before["groups"].get(GROUP),
                         "other_groups_unchanged": {k: v for k, v in after["groups"].items() if k != GROUP} ==
                         {k: v for k, v in before["groups"].items() if k != GROUP},
                         "stale_car_field": bool(entry.get("car")) and entry.get("car") == (before["groups"].get(GROUP) or {}).get("car")}
    rep["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rep["next"] = "docs/permits-publish.md stage 2 (upload) - needs Utku's OK and Filebase credentials"
    json.dump(rep, open(os.path.join(out, "READY.json"), "w"), indent=1)
    log("READY " + json.dumps({"root": rep["steps"]["hash"].get("root"), "tables": exp.get("root")}))


if __name__ == "__main__":
    main()
