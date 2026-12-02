#!/usr/bin/env python3
"""County PR #2 after conversion, sized for this orb's 60 GB disk. Stops (writes PIPELINE-FAILED, uploads nothing more)
on any failed check. Steps, each deleting the previous step's input once checked:
  1 wait for the BCAD runner; ledger must cover all 748,614 captured accounts; delete the raw captures
  2 merge_full_county.py --consume (each property's inputs deleted as its output is written)
  3 validate the group (live lexicon; network failures retried)
  4 hash in chunks of CHUNK properties (a multiple of 5,000) over the sorted ZIP names, the CLI's own order; hashed ZIPs
    to /dev/shm and dropped; each chunk's group ZIPs deleted once hashed
  5 assemble-car.mjs --consume: one CAR, byte-identical to a single `hash` run (proven on 29,418 properties)
  6 validate the CAR (six checks); counts gate (before/kept/added/dropped/held/after)
  7 upload <root>.car and <root>.import.car (import=car) in parallel, while export-tables runs on the CAR
  8 tables import CAR (root = tables root, parts = Kubo raw-leaves UnixFS) uploaded with import=car
  9 head-object, car CID, pin/ls of both roots, hashed readback
usage: pipeline2.py
"""
import base64, csv, glob, json, os, shutil, subprocess, sys, time

H = os.path.expanduser("~")
B = f"{H}/code/oracle-bexar-convert/bexar-convert"
W = f"{H}/bexar-data/converted/_work"
OUT = f"{W}/publish/county/pr2"
HERE = "/home/user/workspace/.amp/in/orb-backup"
S3 = f"{HERE}/s3.sh"
CLI = f"{H}/bexar-data/bin/elephant-cli"
SHM = "/dev/shm/pr2"
CHUNK = 50000
SHARD = 5000
LIVE = f"{W}/schema-cache-live/pr2"
env_fb = dict(l.strip().split("=", 1) for l in open(f"{H}/.config/bexar/filebase.env") if "=" in l)
BUCKET = env_fb["FILEBASE_BUCKET"]
KEY = "atlas/TX/bexar/county"
os.makedirs(OUT, exist_ok=True)
LOG = open(f"{OUT}/pipeline.log", "a", buffering=1)
REP = {}


def say(m):
    LOG.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + m + "\n")


def save():
    json.dump(REP, open(f"{OUT}/PR2.json", "w"), indent=1)


def fail(m):
    say("FAILED: " + m)
    REP["failed"] = m
    save()
    open(f"{OUT}/PIPELINE-FAILED", "w").write(m + "\n")
    sys.exit(1)


def cli(args, online=True, out_json=None):
    if not os.path.isdir(LIVE):
        shutil.copytree(f"{W}/schema-cache-pinned", LIVE)
        for f in os.listdir(LIVE):
            os.chmod(os.path.join(LIVE, f), 0o644)
    env = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": LIVE, "TOKIO_WORKER_THREADS": "16"}
    env.pop("ELEPHANT_OFFLINE", None)
    if not online:
        env["ELEPHANT_OFFLINE"] = "1"
    delay = 30
    for attempt in range(12):
        p = subprocess.run([CLI, "--json"] + args, capture_output=True, text=True, env=env)
        net = "Failed to load schema manifest" in p.stdout + p.stderr
        if net and attempt < 11:
            say(f"lexicon unreachable, retry in {delay}s"); time.sleep(delay); delay = min(600, delay * 2); continue
        try:
            doc = json.loads(p.stdout)
        except ValueError:
            doc = None
        if out_json:
            json.dump(doc, open(out_json, "w"), indent=1)
        return p.returncode, doc, p.stderr[-1500:]


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    return p.returncode, p.stdout, p.stderr


def free_gb():
    s = os.statvfs(H)
    return round(s.f_bavail * s.f_frsize / 1e9, 1)


def ledger_ids():
    st = {}
    for l in open(f"{H}/bexar-data/converted/bcad/ledger.jsonl"):
        r = json.loads(l)
        st[r["id"]] = r["status"]
    return st


# ---- 1
say("waiting for the BCAD runner")
while True:
    t = json.load(open(f"{H}/bexar-data/converted/progress.json"))["tracks"]["bcad"]
    if t["pending"] == 0 and t["in_flight"] == 0 and t.get("retry_later", 0) == 0 and t["converted"] > 0:
        break
    time.sleep(20)
time.sleep(70)
run(["amp", "orb", "service", "stop", "bcad-runner2"])
st = ledger_ids()
import collections
REP["bcad_ledger"] = dict(collections.Counter(st.values()))
say(f"BCAD ledger {REP['bcad_ledger']}")
if len(st) != 748614:
    fail(f"ledger covers {len(st)} accounts, not 748,614")
lv = collections.Counter()
for l in open(f"{H}/bexar-data/converted/bcad/ledger.jsonl"):
    r = json.loads(l)
    if r["status"] == "valid":
        lv[(r.get("levy") or {}).get("state")] += 1
REP["levy"] = dict(lv)
save()
shutil.rmtree(f"{H}/bexar-data/bcad/captures", ignore_errors=True)
say(f"captures deleted; free {free_gb()} GB")

# ---- 2
g = f"{OUT}/group"
say("merge --consume")
c, o, e = run([sys.executable, "-I", f"{B}/publish/merge_full_county.py", f"{W}/publish/published-county/rebuilt",
               f"{W}/publish/county/keep.json", f"{H}/bexar-data/bcad/account-list/in-list-not-published.txt", g,
               f"{OUT}/merge-report.json", "--consume", "--workers", "16"])
if c:
    fail("merge: " + e[-800:])
m = json.load(open(f"{OUT}/merge-report.json"))
REP["merge"] = {k: v for k, v in m.items() if not isinstance(v, dict)}
REP["merge_lists"] = {k: v for k, v in m.items() if isinstance(v, dict)}
say(f"merge {json.dumps(REP['merge'])}; group {run(['du', '-s', '--block-size=1M', g])[1].split()[0]} MB; free {free_gb()} GB")
save()
for d in (f"{H}/bexar-data/converted/bcad/props", f"{H}/bexar-data/converted/tax-office/props", f"{W}/publish/published-county/rebuilt/props"):
    left = sum(len(fs) for _, _, fs in os.walk(d))
    say(f"{d}: {left} files left after consume")
    shutil.rmtree(d, ignore_errors=True)
for f in (f"{W}/published.sqlite", f"{W}/levy.sqlite"):
    if os.path.exists(f):
        os.remove(f)
say(f"merge inputs removed; free {free_gb()} GB")

# ---- 3
say("validate group")
c, doc, e = cli(["validate", g, "--output-csv", f"{OUT}/group-errors.csv"])
nerr = sum(1 for _ in csv.DictReader(open(f"{OUT}/group-errors.csv"))) if os.path.exists(f"{OUT}/group-errors.csv") else -1
REP["validate_group"] = {"exit": c, "error_rows": nerr, "properties": (doc or {}).get("properties"), "data_groups": (doc or {}).get("data_groups")}
save()
if c or nerr:
    fail(f"group validate exit {c}, {nerr} error rows")
say(f"group valid {REP['validate_group']}")

# ---- 4
names = sorted(f for f in os.listdir(g) if f.endswith(".zip"))
chunks = [names[i:i + CHUNK] for i in range(0, len(names), CHUNK)]
cdir = f"{OUT}/chunks"
os.makedirs(cdir, exist_ok=True)
hs = collections.Counter()
for k, part in enumerate(chunks):
    inp = f"{cdir}/in-{k:03d}"
    os.makedirs(inp, exist_ok=True)
    for f in part:
        os.rename(f"{g}/{f}", f"{inp}/{f}")
    shutil.rmtree(SHM, ignore_errors=True)
    c, doc, e = cli(["hash", inp, "--output-zip", SHM, "--output-csv", f"{cdir}/c{k:03d}.csv", "--output-car", f"{cdir}/c{k:03d}.car"],
                    out_json=f"{cdir}/c{k:03d}.json")
    shutil.rmtree(SHM, ignore_errors=True)
    d = doc or {}
    if c or not d.get("ok") or d.get("not_packed") or d.get("properties") != len(part):
        fail(f"hash chunk {k}: exit {c} {json.dumps({x: d.get(x) for x in ('ok', 'properties', 'packed', 'not_packed', 'errors')})[:600]}")
    for x in ("properties", "packed", "not_packed", "data_groups"):
        hs[x] += d.get(x) or 0
    shutil.rmtree(inp)
    say(f"hashed chunk {k + 1}/{len(chunks)}: {len(part)} properties, root {d['car']['root']}; free {free_gb()} GB")
os.rmdir(g)
REP["hash"] = dict(hs)
save()

# ---- 5
car = f"{OUT}/bexar-county.car"
args = ["node", f"{HERE}/assemble-car.mjs", car, str(SHARD), "--consume"]
for k in range(len(chunks)):
    args += [f"{cdir}/c{k:03d}.car", f"{cdir}/c{k:03d}.csv"]
c, o, e = run(args, cwd=HERE)
if c:
    fail("assemble: " + e[-800:])
REP["car"] = json.loads(o.strip().splitlines()[-1])
ROOT = REP["car"]["root"]
save()
say(f"CAR {json.dumps(REP['car'])}; free {free_gb()} GB")

# ---- 6
c, doc, e = cli(["validate", car, "--output-csv", f"{OUT}/car-errors.csv"], out_json=f"{OUT}/car-validate.json")
v = doc or {}
REP["validate_car"] = {k: v.get(k) for k in ("valid", "errors", "blocks", "properties", "data_groups")}
save()
if c or v.get("valid") is not True or any((v.get("errors") or {}).values()):
    fail(f"CAR validate {json.dumps(REP['validate_car'])}")
nk = json.load(open(f"{W}/publish/county/not-kept.json"))
keep = json.load(open(f"{W}/publish/county/keep.json"))
drop = sum(len(x) for k, x in nk.items() if k.startswith("drop_"))
held = len(nk["hold_new_2027_account"])
kept = m.get("kept_bcad_record", 0) + m["kept_published_record_count"]
added = m.get("gap_bcad_record", 0)
after = m["output_properties"]
counts = {"before": 729119, "kept": kept, "kept_bcad_record": m.get("kept_bcad_record"), "kept_published_record": m["kept_published_record_count"],
          "added": added, "dropped": drop, "held": held, "after": after}
REP["counts"] = counts
ok = (kept == len(keep) == 709970 and len(keep) + drop + held == 729119 and kept + added == after
      and hs["properties"] == hs["packed"] == after and hs["not_packed"] == 0 and v.get("properties") == after == REP["car"]["properties"]
      and REP["validate_group"]["properties"] == after)
save()
if not ok:
    fail(f"counts do not add up: {json.dumps(counts)} hash {dict(hs)}")
say(f"CAR valid, counts add up {json.dumps(counts)}")

# ---- 7
def s3cp(src, key, meta=None):
    return subprocess.Popen([S3, "s3", "cp", src, f"s3://{BUCKET}/{KEY}/{key}", "--only-show-errors"] + (["--metadata", meta] if meta else []),
                            stdout=LOG, stderr=LOG)

say(f"uploading {ROOT}.car and {ROOT}.import.car")
u1 = s3cp(car, f"{ROOT}.car")
u2 = s3cp(car, f"{ROOT}.import.car", "import=car")
page = f"{OUT}/atlas/counties/TX/bexar.json"
os.makedirs(os.path.dirname(page), exist_ok=True)
c, o, e = run(["git", "-C", f"{H}/atlas", "show", "origin/publish/tx-bexar-county:counties/TX/bexar.json"])
if c:
    fail("PR #1 page: " + e)
open(page + ".pr1", "w").write(o)
shutil.copy(page + ".pr1", page)
c, doc, e = cli(["export-tables", car, "--output", f"{OUT}/tables", "--output-json", f"{OUT}/tables-export.json", "--atlas-page", page,
                 "--county", "bexar", "--state", "TX", "--fips", "48029"])
if c:
    fail("export-tables: " + e[-800:])
exp = json.load(open(f"{OUT}/tables-export.json"))
TROOT = exp["root"]
before, after_page = json.load(open(page + ".pr1")), json.load(open(page))
REP["tables"] = {"root": TROOT, "parts": exp.get("parts"), "rows": {k: x.get("rows") for k, x in (exp.get("tables") or {}).items()},
                 "other_groups_unchanged": {k: x for k, x in after_page["groups"].items() if k != "county"} == {k: x for k, x in before["groups"].items() if k != "county"}}
save()
if not REP["tables"]["other_groups_unchanged"] or exp.get("countyRoot") != ROOT:
    fail("export-tables page/root check")
say(f"tables root {TROOT}")

# ---- 8
c, o, e = run(["node", f"{HERE}/tables-car.mjs", f"{OUT}/tables", TROOT, f"{OUT}/tables-import.car"], cwd=HERE)
if c:
    fail("tables import CAR: " + e[-600:])
REP["tables_car"] = json.loads(o.strip().splitlines()[-1])
save()
u3 = s3cp(f"{OUT}/tables-import.car", f"{TROOT}.tables.import.car", "import=car")
for name, u in (("car", u1), ("import", u2), ("tables import", u3)):
    if u.wait():
        fail(f"{name} upload exit {u.returncode}")
    say(f"uploaded {name}")

# ---- 9
heads = {}
for k in (f"{ROOT}.car", f"{ROOT}.import.car", f"{TROOT}.tables.import.car"):
    c, o, e = run([S3, "s3api", "head-object", "--bucket", BUCKET, "--key", f"{KEY}/{k}", "--output", "json"])
    if c:
        fail(f"head {k}: {e[-300:]}")
    h = json.loads(o)
    heads[k] = {"bytes": h.get("ContentLength"), "metadata": h.get("Metadata")}
REP["objects"] = heads
q = {k.lower(): x for k, x in heads[f"{ROOT}.car"]["metadata"].items()}["cid"]
A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
n = 0
for ch in q:
    n = n * 58 + A.index(ch)
CAR_CID = "b" + base64.b32encode(bytes([1, 0x70]) + n.to_bytes(34, "big")).decode().lower().rstrip("=") if q.startswith("Qm") else q
REP["car_cid"] = CAR_CID
for k, want in ((f"{ROOT}.import.car", ROOT), (f"{TROOT}.tables.import.car", TROOT)):
    md = {a.lower(): b for a, b in heads[k]["metadata"].items()}
    if md.get("cid") != want:
        fail(f"{k}: object cid {md.get('cid')} != {want}")
if heads[f"{ROOT}.car"]["bytes"] != os.path.getsize(car):
    fail("car object size differs from the local CAR")
auth = base64.b64encode(f"{env_fb['FILEBASE_ACCESS_KEY']}:{env_fb['FILEBASE_SECRET_KEY']}:{BUCKET}".encode()).decode()
pins = {}
for cid in (ROOT, TROOT, "bafkreiaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"):
    for i in range(40):
        c, o, e = run(["curl", "-sS", "-m", "120", "-X", "POST", "-H", f"Authorization: Bearer {auth}",
                       f"https://rpc.filebase.io/api/v0/pin/ls?arg={cid}&type=all"])
        if "recursive" in o or cid.startswith("bafkreiaaaa"):
            break
        time.sleep(30)
    pins[cid] = o.strip()[:200]
REP["pin_ls"] = pins
save()
if "recursive" not in pins[ROOT] or "recursive" not in pins[TROOT] or "recursive" in pins["bafkreiaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]:
    fail("pin/ls")
c, o, e = run([sys.executable, "-I", f"{HERE}/readback.py", ROOT, TROOT])
open(f"{OUT}/readback.txt", "w").write(o + e)
if c:
    fail("readback: " + (o + e)[-400:])
REP["readback"] = o.strip().splitlines()
pg = json.load(open(page))
pg["groups"]["county"]["car"] = CAR_CID
json.dump(pg, open(page, "w"), indent=2)
open(page, "a").write("\n")
REP["page_entry"] = pg["groups"]["county"]
save()
say("DONE")
open(f"{OUT}/PIPELINE-DONE", "w").write("ok\n")
