#!/usr/bin/env python3
"""County PR #2b (publish/tx-bexar-county-3): #190's County group read back from its uploaded CAR, plus the Clerk deeds
and the 2,742 probe-found accounts; streamed like stream.py (the county CAR is never whole on disk).
  0 output list = #190's 748,618 ZIP names + the probe accounts (BCAD + Tax Office, ~/pr2b/probe-merged), sorted by ZIP
    name (the CLI's order), in chunks of CHUNK (a multiple of 5,000)
  per chunk k:
    1 every #190 chunk j it needs is range-read from #190's CAR (gateway, retried) and turned back into property ZIPs by
      unpack_merge.py (re-hash proven byte-identical on chunk 0) with the Clerk deeds merged (merge_county.py rule); the
      chunk group = those ZIPs (moved, same disk) + its probe ZIPs. While chunk k validates, hashes and exports, the #190
      chunks that chunk k+1 needs are read and unpacked in the background (one chunk ahead; upload order unchanged)
    2-5 as stream.py: validate online (0 error rows), hash, CAR validate offline, export-tables, multipart upload of the
      chunk's blocks to the pr2b keys
  end: as stream.py, with the counts gate over #190 + probe and the Clerk totals; page entry from c7a6581 (#190's head)
Any failed check: PIPELINE-FAILED; nothing is completed.
"""
import base64, collections, concurrent.futures as cf, csv, json, math, os, shutil, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpu

H = os.path.expanduser("~")
B = f"{H}/code/oracle-bexar-convert/bexar-convert"
W = f"{H}/bexar-data/converted/_work"
OUT = f"{W}/publish/county/pr2b"
OLD = f"{W}/publish/county/pr2s"
P = f"{H}/pr2b"
STAGE = f"{P}/stage"
CAR190 = "bafybeigknxjnjuwbrqgwlqvvn3psnapzkjzcggndn37vqx52sey3dm63yi"
HERE = "/home/user/workspace/.amp/in/orb-backup"
CLI = f"{H}/bexar-data/bin/elephant-cli"
SHM = "/dev/shm/pr2b/s"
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
REP = json.load(open(f"{OUT}/PR2B.json")) if os.path.exists(f"{OUT}/PR2B.json") else {}
REP.setdefault("chunks", [])
UP = {}


def say(m):
    LOG.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + m + "\n")


def save():
    json.dump(REP, open(f"{OUT}/PR2B.json", "w"), indent=1)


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
    if f < 8:
        fail(f"free space {f} GB < 8 GB at {where}")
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
old_names = json.load(open(f"{P}/old-names.json"))
probe = [l.strip() for l in open(f"{P}/probe-valid-ids.txt") if l.strip()]
if len(old_names) != 748618 or len(probe) != 2742 or set(old_names) & set(probe):
    fail(f"inputs: {len(old_names)} #190 properties, {len(probe)} probe accounts")
if sorted(os.listdir(f"{P}/probe-merged")) != sorted(f"{i}.zip" for i in probe):
    fail("probe-merged does not hold exactly the probe accounts")
OFF = json.load(open(f"{HERE}/pr2-chunk-offsets.json"))["chunks"]
old_chunk = {i: n // CHUNK for n, i in enumerate(old_names)}
probe_set = set(probe)
names = sorted([f"{i}.zip" for i in old_names] + [f"{i}.zip" for i in probe])
chunks = [[n[:-4] for n in names[i:i + CHUNK]] for i in range(0, len(names), CHUNK)]
need = [sorted({old_chunk[i] for i in ids if i in old_chunk}) for ids in chunks]
last_use = {}
for k, js in enumerate(need):
    for j in js:
        last_use[j] = k
REP["output_properties_planned"] = len(names)
say(f"{len(names)} output properties ({len(old_names)} from #190, {len(probe)} probe) in {len(chunks)} chunks")
save()
os.makedirs(STAGE, exist_ok=True)
DL = {}
UNPACK_WORKERS = int(os.environ.get("UNPACK_WORKERS", "12"))
TIMES = collections.defaultdict(dict)


def fetch(j):
    """Start the ranged read of #190 chunk j's blocks (background)."""
    if j in DL or j >= len(OFF) or os.path.exists(f"{STAGE}/{j:03d}.json"):
        return
    o = f"{P}/dl/body-{j:03d}.bin"
    if os.path.exists(o + ".ok"):
        DL[j] = None
        return
    os.makedirs(f"{P}/dl", exist_ok=True)
    lg = open(f"{P}/dl/body-{j:03d}.log", "w")
    TIMES[j]["dl_start"] = time.time()
    DL[j] = subprocess.Popen([sys.executable, "-I", f"{HERE}/range_get.py", CAR190, str(OFF[j]["start"]), str(OFF[j]["end"]), o],
                             stdout=lg, stderr=lg)


def staged(j):
    """#190 chunk j as property ZIPs with the Clerk deeds merged, in STAGE/<j>; returns its unpack_merge report."""
    rp = f"{STAGE}/{j:03d}.json"
    if os.path.exists(rp):
        return json.load(open(rp))
    fetch(j)
    o = f"{P}/dl/body-{j:03d}.bin"
    p = DL.get(j)
    if p is not None and p.wait():
        fail(f"range read of #190 chunk {j}: {open(o[:-4] + '.log').read()[-400:]}")
    want = OFF[j]["end"] - OFF[j]["start"]
    if os.path.getsize(o) != want:
        fail(f"#190 chunk {j} body {os.path.getsize(o)} bytes, want {want}")
    open(o + ".ok", "w").write("ok\n")
    t = time.time()
    if "dl_start" in TIMES[j]:
        TIMES[j]["dl_s"] = round(t - TIMES[j]["dl_start"])
    fetch(j + 1)
    guard(f"staging #190 chunk {j}")
    d = f"{STAGE}/{j:03d}"
    shutil.rmtree(d, ignore_errors=True)
    c, out, e = run([sys.executable, "-I", f"{HERE}/unpack_merge.py", o, f"{OLD}/c{j:03d}.csv", d, rp + ".tmp",
                     "--clerk-root", f"{H}/incoming/clerk/x/clerk-out/props", "--workers", str(UNPACK_WORKERS)])
    if c:
        fail(f"unpack_merge #190 chunk {j}: {(out + e)[-800:]}")
    r = json.load(open(rp + ".tmp"))
    want_ids = sorted(old_names[j * CHUNK:(j + 1) * CHUNK])
    if r["ids"] != want_ids:
        fail(f"#190 chunk {j}: unpacked {len(r['ids'])} properties, not its {len(want_ids)}")
    del r["ids"]
    r["unpack_s"] = round(time.time() - t)
    json.dump(r, open(rp + ".tmp", "w"))
    os.replace(rp + ".tmp", rp)
    os.remove(o); os.remove(o + ".ok")
    say(f"#190 chunk {j} staged: {json.dumps(r)} dl {TIMES[j].get('dl_s')} s; free {free_gb()} GB")
    return r


BG = [None]


def stage_ahead(k):
    """Stage, in the background, the #190 chunks chunk k needs (one chunk ahead of the one running)."""
    if k >= len(chunks):
        return
    js = [j for j in need[k] if not os.path.exists(f"{STAGE}/{j:03d}.json")]
    if js:
        BG[0] = threading.Thread(target=lambda: [staged(j) for j in js], daemon=True)
        BG[0].start()


def body(car, root):
    c, o, e = run(["node", f"{HERE}/car-parts.mjs", "body", car, root], cwd=HERE)
    if c:
        fail(f"car-parts body {car}: {e[-400:]}")
    return json.loads(o)


# ---- multipart uploads. S3 has no rename (and Filebase's upload-part-copy returns empty parts), so the keys cannot
# carry the county root, which is known only after the last chunk: fixed keys. Atlas reads by CID, never by key.
# state.json: the uploads, every uploaded part, and per chunk its part range and whether its parts are all up, so a
# stopped run resumes without redoing consumed chunks (a chunk's CAR is deleted only once its parts are recorded).
CARKEY, IMPKEY = f"{KEY}/bexar-county-pr2b.car", f"{KEY}/bexar-county-pr2b.import.car"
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


EXPORTS = {}


def export_tables(k, car, root):
    """export-tables of chunk k's CAR (single-threaded in the CLI), run alongside the next chunk; tables-<k>.ok marks it."""
    tdir = f"{OUT}/tables-{k:03d}"
    shutil.rmtree(tdir, ignore_errors=True)
    t = time.time()
    c, te, e = cli(["export-tables", car, "--output", tdir, "--part-size", "100g"], online=False)
    if c or (te or {}).get("county_root", (te or {}).get("countyRoot")) != root:
        fail(f"export-tables chunk {k}: exit {c} {e[-400:]}")
    open(f"{tdir}.ok", "w").write(json.dumps({"root": root, "seconds": round(time.time() - t)}))
    say(f"chunk {k} tables exported in {round(time.time() - t)} s")


def start_export(k, car, root):
    if not os.path.exists(f"{OUT}/tables-{k:03d}.ok") and k not in EXPORTS:
        EXPORTS[k] = threading.Thread(target=export_tables, args=(k, car, root), daemon=True)
        EXPORTS[k].start()


def join_export(k):
    if k in EXPORTS:
        EXPORTS.pop(k).join()
    if not os.path.exists(f"{OUT}/tables-{k:03d}.ok"):
        fail(f"chunk {k}: tables not exported")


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
    join_export(k)
    os.remove(car)
    say(f"chunk {k} parts {ck['first']}-{ck['first'] + ck['n'] - 1} uploaded; chunk CAR deleted; free {free_gb()} GB")


def done_ok(k):
    p = f"{OUT}/chunk-{k:03d}.ok"
    return json.load(open(p)) if os.path.exists(p) else None


def next_todo(k):
    return next((j for j in range(k, len(chunks)) if not done_ok(j)), None)


pending_upload = None
os.makedirs(SHM, exist_ok=True)
STAGED = REP.setdefault("staged", {})
G = f"{P}/group"  # same disk as STAGE: ZIPs are moved in, not copied
os.makedirs(G, exist_ok=True)
for f in os.listdir(G):  # a stopped run's group: #190 ZIPs back to their stage dirs
    if f[:-4] in old_chunk and os.path.isdir(f"{STAGE}/{old_chunk[f[:-4]]:03d}"):
        os.replace(f"{G}/{f}", f"{STAGE}/{old_chunk[f[:-4]]:03d}/{f}")
    else:
        os.remove(f"{G}/{f}")
for k, ids in enumerate(chunks):
    t0 = time.time()
    f0 = guard(f"chunk {k}")
    car, cs = f"{OUT}/c{k:03d}.car", f"{OUT}/c{k:03d}.csv"
    if S["chunks"].get(str(k), {}).get("uploaded"):
        say(f"chunk {k}: already uploaded")
        continue
    ok = done_ok(k)
    if not ok:
        if BG[0]:
            BG[0].join(); BG[0] = None
        for j in need[k]:
            STAGED[str(j)] = staged(j)
        save()
        g = G
        os.makedirs(g, exist_ok=True)
        n_old = n_probe = 0
        for i in ids:
            if i in probe_set:
                shutil.copyfile(f"{P}/probe-merged/{i}.zip", f"{g}/{i}.zip"); n_probe += 1
            else:
                os.replace(f"{STAGE}/{old_chunk[i]:03d}/{i}.zip", f"{g}/{i}.zip"); n_old += 1
        if len(os.listdir(g)) != len(ids):
            fail(f"chunk {k}: group has {len(os.listdir(g))} ZIPs for {len(ids)} properties")
        for j in need[k]:
            if last_use[j] == k:
                shutil.rmtree(f"{STAGE}/{j:03d}", ignore_errors=True)
        stage_ahead(k + 1)
        m = {"from_190": n_old, "probe": n_probe}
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
        # 4: export-tables in the background (start_export below)
        ok = {"root": root, "validate_group_properties": vg, "validate_car_blocks": v.get("blocks"),
              "merge": m, "seconds": round(time.time() - t0)}
        json.dump(ok, open(f"{OUT}/chunk-{k:03d}.ok", "w"), indent=1)
    # 5
    start_export(k, car, ok["root"])
    bd = body(car, ok["root"])
    wait_upload(pending_upload)  # one chunk's parts in flight at a time
    futs = upload_chunk(k, car, bd)
    pending_upload = (futs, k, car)
    ck = S["chunks"][str(k)]
    say(f"chunk {k + 1}/{len(chunks)}: {len(ids)} properties, root {ok['root']}, {os.path.getsize(car)} bytes, parts {ck['first']}-"
        f"{ck['first'] + ck['n'] - 1} queued; {round(time.time() - t0)} s; free {free_gb()} GB (was {f0})")
wait_upload(pending_upload)
for k in range(len(chunks)):
    join_export(k)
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
TOT = collections.Counter()
for r in STAGED.values():
    for x, y in r.items():
        if isinstance(y, int) and x not in ("blocks", "unpack_s"):
            TOT[x] += y
n190 = sum(ch["merge"]["from_190"] for ch in REP["chunks"])
npr = sum(ch["merge"]["probe"] for ch in REP["chunks"])
after = sum(ch["properties"] for ch in REP["chunks"])
counts = {"before": 748618, "added_probe": npr, "after": after, "clerk_properties": TOT["clerk_properties"],
          "clerk_deeds_replaced": TOT["clerk_deeds_replaced"], "clerk_deeds_added_unmatched": TOT["clerk_deeds_added_unmatched"]}
REP["counts"] = counts
REP["clerk_totals"] = dict(TOT)
save()
if not (n190 == len(old_names) == 748618 and npr == len(probe) == 2742 and after == idx["properties"] == len(names) == 751360
        and len(STAGED) == len(OFF) and TOT["properties"] == 748618 and TOT["clerk_properties"] == 607593
        and TOT["clerk_deeds_replaced"] + TOT["clerk_deeds_added_unmatched"] == 1648706):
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
c, o, e = run(["git", "-C", f"{H}/atlas", "show", "c7a6581:counties/TX/bexar.json"])
if c:
    fail("#190 page: " + e)
pg = json.loads(o)
pg["groups"]["county"] = {"cid": ROOT, "schema": SCHEMA, "tables": TROOT, "car": CAR_CID}
page = f"{OUT}/bexar.json"
open(page, "w").write(json.dumps(pg, indent=2) + "\n")
REP["page_entry"] = pg["groups"]["county"]
save()
say("DONE")
open(f"{OUT}/PIPELINE-DONE", "w").write("ok\n")
