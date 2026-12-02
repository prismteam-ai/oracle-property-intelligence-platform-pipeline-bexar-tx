"""Generate stream_pr2b.py from stream.py (the proven #190 pipeline): new inputs (unpack + Clerk + probe), new keys,
new counts gate, page base c7a6581, and the next chunk's #190 inputs staged in the background while a chunk runs."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
s = open(f"{HERE}/stream.py").read()


def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (old[:80], s.count(old))
    s = s.replace(old, new)


a = s.index('"""'); b = s.index('"""', a + 3) + 3
s = s[:a] + '''"""County PR #2b (publish/tx-bexar-county-3): #190's County group read back from its uploaded CAR, plus the Clerk deeds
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
"""''' + s[b:]
rep('OUT = f"{W}/publish/county/pr2s"', 'OUT = f"{W}/publish/county/pr2b"\nOLD = f"{W}/publish/county/pr2s"\nP = f"{H}/pr2b"\n'
    'STAGE = f"{P}/stage"\nCAR190 = "bafybeigknxjnjuwbrqgwlqvvn3psnapzkjzcggndn37vqx52sey3dm63yi"')
rep('SHM = "/dev/shm/pr2"', 'SHM = "/dev/shm/pr2b/s"')
rep('PR2.json', 'PR2B.json', 3)
rep('    if f < 5:\n        fail(f"free space {f} GB < 5 GB at {where}")', '    if f < 8:\n        fail(f"free space {f} GB < 8 GB at {where}")')
rep('bexar-county-pr2.car', 'bexar-county-pr2b.car')
rep('bexar-county-pr2.import.car', 'bexar-county-pr2b.import.car')

a = s.index('# ---- 0'); b = s.index('def body(car, root):')
s = s[:a] + '''# ---- 0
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
    open(o + ".ok", "w").write("ok\\n")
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


''' + s[b:]

rep('''for d in os.listdir(OUT):  # prepared inputs of a stopped run: regenerated
    if d.startswith("prep-"):
        shutil.rmtree(f"{OUT}/{d}")
pending_upload = None
os.makedirs(SHM, exist_ok=True)
j = next_todo(0)
prep = (j, prepare(j)) if j is not None else None
''', '''pending_upload = None
os.makedirs(SHM, exist_ok=True)
STAGED = REP.setdefault("staged", {})
G = f"{P}/group"  # same disk as STAGE: ZIPs are moved in, not copied
os.makedirs(G, exist_ok=True)
for f in os.listdir(G):  # a stopped run's group: #190 ZIPs back to their stage dirs
    if f[:-4] in old_chunk and os.path.isdir(f"{STAGE}/{old_chunk[f[:-4]]:03d}"):
        os.replace(f"{G}/{f}", f"{STAGE}/{old_chunk[f[:-4]]:03d}/{f}")
    else:
        os.remove(f"{G}/{f}")
''')

a = s.index('        pk, (d, procs) = prep'); b = s.index('        # 2\n')
s = s[:a] + '''        if BG[0]:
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
''' + s[b:]
rep('''              "merge": {x: y for x, y in m.items() if not isinstance(y, dict)}, "kept_published_record": m["kept_published_record"]}''',
    '''              "merge": m, "seconds": round(time.time() - t0)}''')

a = s.index('nk = json.load(open(f"{W}/publish/county/not-kept.json"))'); b = s.index('say(f"counts add up')
s = s[:a] + '''TOT = collections.Counter()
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
''' + s[b:]
rep('''for ch in REP["chunks"]:
    for x, y in ch["merge"].items():''', '''for ch in []:
    for x, y in ch["merge"].items():''', 0) if 'for ch in REP["chunks"]:\n    for x, y in ch["merge"].items():' not in s else None
rep('"origin/publish/tx-bexar-county:counties/TX/bexar.json"', '"c7a6581:counties/TX/bexar.json"')
rep('fail("PR #1 page: " + e)', 'fail("#190 page: " + e)')
open(f"{HERE}/stream_pr2b.py", "w").write(s)
print("ok")
