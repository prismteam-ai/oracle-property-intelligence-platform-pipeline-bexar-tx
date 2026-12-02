#!/usr/bin/env python3
"""County PR #2, streamed: the county CAR is never whole on disk (coordinator plan, 2026-11-27 03:0x).
  0 wait for the BCAD runner; ledger must cover 748,614; output list = every kept account + every valid gap account,
    sorted by ZIP name (the CLI's order), in chunks of CHUNK (a multiple of 5,000)
  per chunk k (the next chunk's rebuilt published records and Tax Office subset are prepared while k runs):
    1 merge_full_county.py --only --consume into /dev/shm (BCAD props, rebuilt records, Tax Office subset deleted)
    2 validate the chunk group online (0 error rows)
    3 hash the chunk -> chunk CAR + CSV; validate the chunk CAR offline (six checks)
    4 export-tables on the chunk CAR (one part per table)
    5 its blocks (car-parts.mjs body) go up as the next parts of two multipart uploads, <root>.car and
      <root>.import.car (import=car), 256 MiB parts, 16 at a time; part 1 (header + the first slice of chunk 0) is
      held back; the chunk CAR is deleted once its parts are up
  end: CountyIndex over all chunks (checked against every chunk's root); counts gate; part 1 and the CountyIndex part
       uploaded; both uploads completed (ETag = md5 of part md5s); merge_tables.py; tables import CAR uploaded;
       head-object, pin/ls, hashed readback; Atlas page entry
Any failed check: PIPELINE-FAILED, both multipart uploads aborted, nothing completed.
"""
import base64, collections, concurrent.futures as cf, csv, json, math, os, shutil, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

H = os.path.expanduser("~")
B = f"{H}/code/oracle-bexar-convert/bexar-convert"
W = f"{H}/bexar-data/converted/_work"
OUT = f"{W}/publish/county/pr2s"
HERE = "/home/user/workspace/.amp/in/orb-backup"
CLI = f"{H}/bexar-data/bin/elephant-cli"
SHM = "/dev/shm/pr2"
CHUNK, SHARD, PART, PAR = 50000, 5000, 256 << 20, 16
LIVE = f"{W}/schema-cache-live/pr2"
KEY = "atlas/TX/bexar/county"
SCHEMA = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq"
os.makedirs(OUT, exist_ok=True)
LOG = open(f"{OUT}/pipeline.log", "a", buffering=1)
if os.path.exists(f"{OUT}/PIPELINE-FAILED") or os.path.exists(f"{OUT}/PIPELINE-DONE"):
    while True:  # never rerun on the service's restart; resume by hand (remove PIPELINE-FAILED)
        time.sleep(3600)
STATE = f"{OUT}/state.json"
REP = json.load(open(f"{OUT}/PR2.json")) if os.path.exists(f"{OUT}/PR2.json") else {}
REP.setdefault("chunks", [])
UP = {}


def say(m):
    LOG.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + m + "\n")


def save():
    json.dump(REP, open(f"{OUT}/PR2.json", "w"), indent=1)


def fail(m):
    """Stop. The multipart uploads are kept (state.json) so a fixed run resumes them; nothing is completed."""
    say("FAILED: " + m)
    REP["failed"] = m
    save()
    open(f"{OUT}/PIPELINE-FAILED", "w").write(m + "\n")
    os._exit(1)


def free_gb():
    s = os.statvfs(H)
    return round(s.f_bavail * s.f_frsize / 1e9, 1)


def guard(where):
    f = free_gb()
    if f < 5:
        fail(f"free space {f} GB < 5 GB at {where}")
    return f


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
        if "Failed to load schema manifest" in p.stdout + p.stderr and attempt < 11:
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


def ledger(track):
    st = {}
    for l in open(f"{H}/bexar-data/converted/{track}/ledger.jsonl"):
        r = json.loads(l)
        st[r["id"]] = r["status"]
    return st


# ---- 0
say("waiting for the BCAD runner")
while True:
    t = json.load(open(f"{H}/bexar-data/converted/progress.json"))["tracks"]["bcad"]
    if t["pending"] == 0 and t["in_flight"] == 0 and t.get("retry_later", 0) == 0 and t["converted"] > 0:
        break
    guard("conversion")
    time.sleep(20)
time.sleep(70)
run(["amp", "orb", "service", "stop", "bcad-runner2"])
run(["amp", "orb", "service", "stop", "capture-gc"])
st = ledger("bcad")
REP["bcad_ledger"] = dict(collections.Counter(st.values()))
REP["bcad_not_valid"] = {i: s for i, s in st.items() if s != "valid"}
say(f"BCAD ledger {REP['bcad_ledger']}")
if len(st) != 748614:
    fail(f"ledger covers {len(st)} accounts, not 748,614")
save()
shutil.rmtree(f"{H}/bexar-data/bcad/captures", ignore_errors=True)
for f in (f"{W}/published.sqlite", f"{W}/levy.sqlite"):
    if os.path.exists(f):
        os.remove(f)
say(f"captures and runner databases deleted; free {free_gb()} GB")

keep = json.load(open(f"{W}/publish/county/keep.json"))
pub_ids = json.load(open(f"{W}/publish/pub-ids.json"))
kept_ids = {pub_ids[pc]: pc for pc in keep}
gap_all = [l.strip() for l in open(f"{H}/bexar-data/bcad/account-list/in-list-not-published.txt") if l.strip()]
gap = [i for i in gap_all if st.get(i) == "valid"]
REP["gap_not_added"] = {i: f"BCAD conversion {st.get(i) or 'missing (not captured)'}" for i in gap_all if st.get(i) != "valid"}
names = sorted([f"{i}.zip" for i in kept_ids] + [f"{i}.zip" for i in gap])
if len(set(names)) != len(names):
    fail("duplicate output names")
chunks = [[n[:-4] for n in names[i:i + CHUNK]] for i in range(0, len(names), CHUNK)]
REP["output_properties_planned"] = len(names)
say(f"{len(names)} output properties in {len(chunks)} chunks")
save()
tax = ledger("tax-office")


def prepare(k):
    """Rebuilt published records and the Tax Office subset of chunk k (background processes)."""
    d = f"{OUT}/prep-{k:03d}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    ids = chunks[k]
    open(f"{d}/ids.txt", "w").write("\n".join(ids) + "\n")
    json.dump([kept_ids[i] for i in ids if i in kept_ids], open(f"{d}/targets.json", "w"))
    open(f"{d}/tax-ids.txt", "w").write("\n".join(i for i in ids if tax.get(i) == "valid") + "\n")
    lr, lt = open(f"{d}/rebuild.log", "w"), open(f"{d}/tax.log", "w")
    return d, [subprocess.Popen([sys.executable, "-I", f"{B}/publish/rebuild_published_county.py", "build", f"{W}/publish/published-county",
                                 f"{W}/lexicon", f"{d}/targets.json", f"{d}/pub", "--chunks", "5"], stdout=lr, stderr=lr),
               subprocess.Popen([sys.executable, "-I", f"{HERE}/unpack_tax_subset.py", f"{H}/incoming/tax-office", f"{d}/tax-ids.txt",
                                 f"{d}/tax"], stdout=lt, stderr=lt)]


def body(car, root):
    c, o, e = run(["node", f"{HERE}/car-parts.mjs", "body", car, root], cwd=HERE)
    if c:
        fail(f"car-parts body {car}: {e[-400:]}")
    return json.loads(o)


# ---- multipart uploads. S3 has no rename (and Filebase's upload-part-copy returns empty parts), so the keys cannot
# carry the county root, which is known only after the last chunk: fixed keys. Atlas reads by CID, never by key.
# state.json: the uploads, every uploaded part, and per chunk its part range and whether its parts are all up, so a
# stopped run resumes without redoing consumed chunks (a chunk's CAR is deleted only once its parts are recorded).
CARKEY, IMPKEY = f"{KEY}/bexar-county-pr2.car", f"{KEY}/bexar-county-pr2.import.car"
S = json.load(open(STATE)) if os.path.exists(STATE) else {}
if not S:
    S = {"uploads": {"car": [CARKEY, mpu.create(CARKEY)], "import": [IMPKEY, mpu.create(IMPKEY, "import=car")]},
         "parts": {"car": {}, "import": {}}, "next_part": 2, "chunks": {}}
    json.dump(S, open(STATE, "w"), indent=1)
    say(f"multipart uploads created: {S['uploads']['car'][1]} {S['uploads']['import'][1]}")
else:
    say(f"resuming: chunks {sorted(S['chunks'])}, next part {S['next_part']}")
UP.update({t: tuple(v) for t, v in S["uploads"].items()})
REP["keys"] = {"car": CARKEY, "import": IMPKEY}
pool = cf.ThreadPoolExecutor(PAR)
slock = threading.Lock()


def save_state():
    with slock:
        json.dump(S, open(STATE + ".tmp", "w"), indent=1)
        os.replace(STATE + ".tmp", STATE)


def put_slice(n, src, a, b):
    path = f"{SHM}/s-{n:05d}.bin"
    with open(path, "wb") as o, open(src, "rb") as i:
        i.seek(a)
        left = b - a
        while left:
            x = i.read(min(left, 1 << 24)); o.write(x); left -= len(x)
    try:
        for t in ("car", "import"):
            p = mpu.upload_part(UP[t][0], UP[t][1], n, path)
            with slock:
                S["parts"][t][str(n)] = p
    finally:
        os.remove(path)


def slices(total):
    n = max(1, math.ceil(total / PART))
    return [(total * j // n, total * (j + 1) // n) for j in range(n)]


def upload_chunk(k, car, bd):
    """Queue chunk k's parts (numbers fixed in state.json the first time); returns the futures."""
    ck = S["chunks"].setdefault(str(k), {})
    if k == 0:
        hl = bd["start"]
        sl = slices(hl + bd["end"] - bd["start"])
        ck["hdr_len"], ck["p1_len"] = hl, sl[0][1] - hl
        with open(f"{OUT}/part1-body.bin", "wb") as o, open(car, "rb") as i:
            i.seek(bd["start"]); o.write(i.read(ck["p1_len"]))
        rest = [(bd["start"] + a - hl, bd["start"] + b - hl) for a, b in sl[1:]]
    else:
        rest = [(bd["start"] + a, bd["start"] + b) for a, b in slices(bd["end"] - bd["start"])]
    if "first" not in ck:
        ck["first"] = S["next_part"]
        S["next_part"] += len(rest)
    ck.update({"n": len(rest), "body_bytes": bd["end"] - bd["start"], "uploaded": False})
    save_state()
    return [pool.submit(put_slice, ck["first"] + j, car, a, b) for j, (a, b) in enumerate(rest)]


def wait_upload(pu):
    if not pu:
        return
    futs, k, car = pu
    for f in futs:
        try:
            f.result()
        except Exception as ex:
            fail(f"upload chunk {k}: {ex}")
    ck = S["chunks"][str(k)]
    for t in ("car", "import"):
        if not all(str(n) in S["parts"][t] for n in range(ck["first"], ck["first"] + ck["n"])):
            fail(f"chunk {k}: {t} parts missing")
    ck["uploaded"] = True
    save_state()
    os.remove(car)
    say(f"chunk {k} parts {ck['first']}-{ck['first'] + ck['n'] - 1} uploaded; chunk CAR deleted; free {free_gb()} GB")


def done_ok(k):
    p = f"{OUT}/chunk-{k:03d}.ok"
    return json.load(open(p)) if os.path.exists(p) else None


def next_todo(k):
    return next((j for j in range(k, len(chunks)) if not done_ok(j)), None)


for d in os.listdir(OUT):  # prepared inputs of a stopped run: regenerated
    if d.startswith("prep-"):
        shutil.rmtree(f"{OUT}/{d}")
pending_upload = None
os.makedirs(SHM, exist_ok=True)
j = next_todo(0)
prep = (j, prepare(j)) if j is not None else None
for k, ids in enumerate(chunks):
    t0 = time.time()
    f0 = guard(f"chunk {k}")
    car, cs = f"{OUT}/c{k:03d}.car", f"{OUT}/c{k:03d}.csv"
    if S["chunks"].get(str(k), {}).get("uploaded"):
        say(f"chunk {k}: already uploaded")
        continue
    ok = done_ok(k)
    if not ok:
        pk, (d, procs) = prep
        assert pk == k, (pk, k)
        for p in procs:
            if p.wait():
                fail(f"chunk {k} prepare: {open(d + '/rebuild.log').read()[-400:]} {open(d + '/tax.log').read()[-400:]}")
        # 1
        g = f"{SHM}/group"
        shutil.rmtree(g, ignore_errors=True)
        rep = f"{OUT}/merge-{k:03d}.json"
        c, o, e = run([sys.executable, "-I", f"{B}/publish/merge_full_county.py", f"{d}/pub", f"{W}/publish/county/keep.json",
                       f"{H}/bexar-data/bcad/account-list/in-list-not-published.txt", g, rep, "--consume", "--workers", "16",
                       "--ids", f"{W}/publish/pub-ids.json", "--only", f"{d}/ids.txt", "--tax", f"{d}/tax"])
        if c:
            fail(f"merge chunk {k}: {e[-800:]}")
        m = json.load(open(rep))
        shutil.rmtree(d)
        j = next_todo(k + 1)
        prep = (j, prepare(j)) if j is not None else None
        if m["output_properties"] != len(ids):
            fail(f"merge chunk {k}: {m['output_properties']} outputs for {len(ids)} accounts")
        # 2
        ecsv = f"{OUT}/group-errors-{k:03d}.csv"
        c, doc, e = cli(["validate", g, "--output-csv", ecsv])
        nerr = sum(1 for _ in csv.DictReader(open(ecsv))) if os.path.exists(ecsv) else -1
        vg = (doc or {}).get("properties")
        if c or nerr or vg != len(ids):
            fail(f"chunk {k} group validate exit {c}, {nerr} error rows, {vg} properties: {e[-300:]}")
        # 3
        z = f"{SHM}/z"
        shutil.rmtree(z, ignore_errors=True)
        c, doc, e = cli(["hash", g, "--output-zip", z, "--output-csv", cs, "--output-car", car], out_json=f"{OUT}/hash-{k:03d}.json")
        shutil.rmtree(z, ignore_errors=True)
        shutil.rmtree(g, ignore_errors=True)
        h = doc or {}
        if c or not h.get("ok") or h.get("not_packed") or h.get("properties") != len(ids) or h.get("packed") != len(ids):
            fail(f"hash chunk {k}: exit {c} {json.dumps({x: h.get(x) for x in ('ok', 'properties', 'packed', 'not_packed', 'errors')})[:600]} {e[-300:]}")
        root = h["car"]["root"]
        c, v, e = cli(["validate", car, "--output-csv", f"{OUT}/car-errors-{k:03d}.csv"], online=False)
        v = v or {}
        if c or v.get("valid") is not True or any((v.get("errors") or {}).values()) or v.get("properties") != len(ids):
            fail(f"chunk {k} CAR validate {json.dumps({x: v.get(x) for x in ('valid', 'errors', 'properties')})}")
        # 4
        tdir = f"{OUT}/tables-{k:03d}"
        shutil.rmtree(tdir, ignore_errors=True)
        c, te, e = cli(["export-tables", car, "--output", tdir, "--part-size", "100g"], online=False)
        if c or (te or {}).get("county_root", (te or {}).get("countyRoot")) != root:
            fail(f"export-tables chunk {k}: exit {c} {e[-400:]}")
        ok = {"root": root, "validate_group_properties": vg, "validate_car_blocks": v.get("blocks"),
              "merge": {x: y for x, y in m.items() if not isinstance(y, dict)}, "kept_published_record": m["kept_published_record"]}
        json.dump(ok, open(f"{OUT}/chunk-{k:03d}.ok", "w"), indent=1)
    # 5
    bd = body(car, ok["root"])
    wait_upload(pending_upload)  # one chunk's parts in flight at a time
    futs = upload_chunk(k, car, bd)
    pending_upload = (futs, k, car)
    ck = S["chunks"][str(k)]
    say(f"chunk {k + 1}/{len(chunks)}: {len(ids)} properties, root {ok['root']}, {os.path.getsize(car)} bytes, parts {ck['first']}-"
        f"{ck['first'] + ck['n'] - 1} queued; {round(time.time() - t0)} s; free {free_gb()} GB (was {f0})")
wait_upload(pending_upload)
for k in range(len(chunks)):
    ok = done_ok(k); ck = S["chunks"][str(k)]
    REP["chunks"] = REP["chunks"][:k] + [{"k": k, "properties": len(chunks[k]), **ok, "parts": [ck["first"], ck["first"] + ck["n"] - 1],
                                         "body_bytes": ck["body_bytes"]}]
roots = [done_ok(k)["root"] for k in range(len(chunks))]
csvs = [f"{OUT}/c{k:03d}.csv" for k in range(len(chunks))]
hdr_len = S["chunks"]["0"]["hdr_len"]
next_part = S["next_part"]
parts = {t: list(S["parts"][t].values()) for t in ("car", "import")}
p1 = (f"{OUT}/part1-body.bin",)
save()

# ---- CountyIndex, counts gate
args = ["node", f"{HERE}/car-parts.mjs", "index", str(SHARD), f"{OUT}/header.bin", f"{OUT}/index.bin"]
for cs, r in zip(csvs, roots):
    args += [cs, r]
c, o, e = run(args, cwd=HERE)
if c:
    fail("CountyIndex: " + e[-600:])
idx = json.loads(o)
ROOT = idx["root"]
REP["car"] = idx
if os.path.getsize(f"{OUT}/header.bin") != hdr_len:
    fail(f"header {os.path.getsize(f'{OUT}/header.bin')} bytes, chunk 0's was {hdr_len}")
nk = json.load(open(f"{W}/publish/county/not-kept.json"))
drop = sum(len(x) for k, x in nk.items() if k.startswith("drop_"))
held = len(nk["hold_new_2027_account"])
TOT = collections.Counter()
for ch in REP["chunks"]:
    for x, y in ch["merge"].items():
        if isinstance(y, int):
            TOT[x] += y
kept = TOT["kept_bcad_record"] + TOT["kept_published_record_count"]
added = TOT["gap_bcad_record"]
after = sum(ch["properties"] for ch in REP["chunks"])
counts = {"before": 729119, "kept": kept, "kept_bcad_record": TOT["kept_bcad_record"], "kept_published_record": TOT["kept_published_record_count"],
          "added": added, "gap_not_added": len(REP["gap_not_added"]), "dropped": drop, "held": held, "after": after}
REP["counts"] = counts
REP["merge_totals"] = dict(TOT)
REP["kept_published_record"] = {i: r for ch in REP["chunks"] for i, r in ch["kept_published_record"].items()}
save()
if not (kept == len(keep) == 709970 and len(keep) + drop + held == 729119 and kept + added == after == idx["properties"] == len(names)
        and added + len(REP["gap_not_added"]) == len(gap_all)):
    fail(f"counts do not add up: {json.dumps(counts)} index {idx['properties']}")
say(f"counts add up {json.dumps(counts)}; root {ROOT}")

# ---- part 1, the CountyIndex part, complete
with open(f"{SHM}/part1.bin", "wb") as o:
    o.write(open(f"{OUT}/header.bin", "rb").read()); o.write(open(p1[0], "rb").read())
last = next_part
for t in ("car", "import"):
    parts[t].append(mpu.upload_part(UP[t][0], UP[t][1], 1, f"{SHM}/part1.bin"))
    parts[t].append(mpu.upload_part(UP[t][0], UP[t][1], last, f"{OUT}/index.bin"))
os.remove(f"{SHM}/part1.bin")
total = hdr_len + sum(ch["body_bytes"] for ch in REP["chunks"]) + os.path.getsize(f"{OUT}/index.bin")
done = {}
for t in ("car", "import"):
    if sum(p["size"] for p in parts[t]) != total:
        fail(f"{t}: parts sum {sum(p['size'] for p in parts[t])} != {total}")
    done[t] = mpu.complete(UP[t][0], UP[t][1], parts[t])
UP.clear()
REP["complete"] = done
REP["car_bytes"] = total
save()
say(f"CAR uploads complete: {json.dumps(done)}")

# ---- tables
TD = f"{OUT}/tables"
c, o, e = run([sys.executable, "-I", f"{HERE}/merge_tables.py", ROOT, TD, str(1 << 30), "--consume"] + [f"{OUT}/tables-{k:03d}" for k in range(len(chunks))])
if c:
    fail("merge_tables: " + (o + e)[-800:])
mt = json.loads(o.strip().splitlines()[-1])
TROOT = mt["root"]
REP["tables"] = mt
save()
if mt["countyRoot"] != ROOT or mt["tables"]["properties"]["rows"] != after:
    fail("tables root/rows check")
for k in range(len(chunks)):
    shutil.rmtree(f"{OUT}/tables-{k:03d}", ignore_errors=True)
c, o, e = run(["node", f"{HERE}/tables-car.mjs", TD, TROOT, f"{OUT}/tables-import.car"], cwd=HERE)
if c:
    fail("tables import CAR: " + e[-600:])
REP["tables_car"] = json.loads(o.strip().splitlines()[-1])
save()
TKEY = f"{KEY}/{TROOT}.tables.import.car"
c, o, e = run([mpu.S3, "s3", "cp", f"{OUT}/tables-import.car", f"s3://{mpu.BUCKET}/{TKEY}", "--only-show-errors", "--metadata", "import=car"])
if c:
    fail("tables upload: " + e[-400:])
say("tables import CAR uploaded")

# ---- checks
heads = {"car": mpu.head(CARKEY), "import": mpu.head(IMPKEY), "tables": mpu.head(TKEY)}
REP["objects"] = heads
save()
for t in ("car", "import"):
    if heads[t]["bytes"] != total or heads[t]["etag"] != done[t]["etag"]:
        fail(f"{t} object: {heads[t]['bytes']} bytes etag {heads[t]['etag']}, want {total} {done[t]['etag']}")
if heads["tables"]["bytes"] != os.path.getsize(f"{OUT}/tables-import.car"):
    fail("tables object size")
for t, want in (("import", ROOT), ("tables", TROOT)):
    if heads[t]["metadata"].get("cid") != want or heads[t]["metadata"].get("pinning-status") != "pinned":
        fail(f"{t}: cid {heads[t]['metadata'].get('cid')} pinning {heads[t]['metadata'].get('pinning-status')}, want {want} pinned")
q = heads["car"]["metadata"]["cid"]
A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
n = 0
for ch in q:
    n = n * 58 + A.index(ch)
CAR_CID = "b" + base64.b32encode(bytes([1, 0x70]) + n.to_bytes(34, "big")).decode().lower().rstrip("=") if q.startswith("Qm") else q
REP["car_cid"] = CAR_CID
env_fb = mpu.env_fb
auth = base64.b64encode(f"{env_fb['FILEBASE_ACCESS_KEY']}:{env_fb['FILEBASE_SECRET_KEY']}:{mpu.BUCKET}".encode()).decode()
pins = {}
for cid in (ROOT, TROOT, CAR_CID):
    for i in range(40):
        c, o, e = run(["curl", "-sS", "-m", "120", "-X", "POST", "-H", f"Authorization: Bearer {auth}",
                       f"https://rpc.filebase.io/api/v0/pin/ls?arg={cid}&type=all"])
        if "recursive" in o:
            break
        time.sleep(30)
    pins[cid] = o.strip()[:200]
REP["pin_ls"] = pins
save()
if not all("recursive" in pins[x] for x in (ROOT, TROOT)):
    fail("pin/ls")
c, o, e = run([sys.executable, "-I", f"{HERE}/readback.py", ROOT, TROOT])
open(f"{OUT}/readback.txt", "w").write(o + e)
if c:
    fail("readback: " + (o + e)[-400:])
REP["readback"] = o.strip().splitlines()
c, o, e = run(["git", "-C", f"{H}/atlas", "show", "origin/publish/tx-bexar-county:counties/TX/bexar.json"])
if c:
    fail("PR #1 page: " + e)
pg = json.loads(o)
pg["groups"]["county"] = {"cid": ROOT, "schema": SCHEMA, "tables": TROOT, "car": CAR_CID}
page = f"{OUT}/bexar.json"
open(page, "w").write(json.dumps(pg, indent=2) + "\n")
REP["page_entry"] = pg["groups"]["county"]
save()
say("DONE")
open(f"{OUT}/PIPELINE-DONE", "w").write("ok\n")
