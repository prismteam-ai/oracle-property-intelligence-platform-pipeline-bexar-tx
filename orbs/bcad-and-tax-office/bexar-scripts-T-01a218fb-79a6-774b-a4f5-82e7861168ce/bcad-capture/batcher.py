"""Hand-off batches and STATUS.json for the orb BCAD capture (tag orb).

Every minute: write batches/STATUS.json. Every 15 min, or once 10,000 new captured accounts are
waiting, pack them into batches/batch-NNNNN.tar (captures/<last3>/<id>.zip + receipts-batch.jsonl),
splitting so no tar exceeds ~60 MB. An account goes into at most one batch: data/batched-ids.txt is
the ledger, and data/batcher-state.json holds the receipts offset already consumed and the last
batch number. A tar already renamed into place but not yet recorded (crash in between) is
recovered from its own receipts-batch.jsonl on the next start.
Batches 1-8 were also split into 3 MiB parts (batch-NNNNN.tar.part000 ...) for downloads that fail on
large files; batches/PARTS.txt gets "name<TAB>parts<TAB>sha256 of the whole tar" once all parts exist.
When the capture reports nothing remaining, write data/DONE, stop it, and pack the rest.
"""
import glob, hashlib, io, json, os, signal, subprocess, sys, tarfile, time

DATA = sys.argv[1] if len(sys.argv) > 1 else "/home/user/bexar-bcad/data"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/home/user/workspace/batches"
RECEIPTS = f"{DATA}/receipts-orb.jsonl"
FAILED = f"{DATA}/failed-orb.jsonl"
PROGRESS = f"{DATA}/progress-orb.json"
LEDGER = f"{DATA}/batched-ids.txt"
STATE = f"{DATA}/batcher-state.json"
INDEX = f"{OUT}/INDEX.txt"
PARTS = f"{OUT}/PARTS.txt"
MAX_TAR = 60_000_000
MAX_PENDING, MAX_AGE = 10_000, 900

now_s = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(msg):
    print(f"{now_s()} {msg}", flush=True)


def atomic_write(path, text):
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def zip_path(rid):
    return f"captures/{rid[-3:].rjust(3, '0')}/{rid}.zip"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_state():
    st = json.load(open(STATE)) if os.path.exists(STATE) else {"offset": 0, "last_batch": 0, "last_batch_at": time.time()}
    ledger = set(open(LEDGER).read().split()) if os.path.exists(LEDGER) else set()
    return st, ledger


def save_state(st):
    atomic_write(STATE, json.dumps(st))


def record(st, ledger, num, name, ids, size, digest):
    """Finish a renamed tar: .sha256, INDEX line, ledger, state (each step safe to redo)."""
    atomic_write(f"{OUT}/{name}.sha256", f"{digest}  {name}\n")
    lines = open(INDEX).read().splitlines() if os.path.exists(INDEX) else []
    if not any(l.split("\t")[0] == name for l in lines):
        with open(INDEX, "a") as f:
            f.write(f"{name}\t{len(ids)}\t{size}\t{digest}\n")
    new = [i for i in ids if i not in ledger]
    with open(LEDGER, "a") as f:
        f.write("".join(i + "\n" for i in new))
        f.flush(); os.fsync(f.fileno())
    ledger.update(new)
    st["last_batch"], st["last_batch_at"] = max(st["last_batch"], num), time.time()


def ensure_parts(name, digest):
    """Split OUT/name into 3 MiB parts and list it in PARTS.txt; the line is written last."""
    lines = open(PARTS).read().splitlines() if os.path.exists(PARTS) else []
    if any(l.split("\t")[0] == name for l in lines):
        return
    for p in glob.glob(f"{OUT}/{name}.part*"):
        os.remove(p)
    subprocess.run(["split", "-b", "3m", "-d", "-a", "3", name, f"{name}.part"], cwd=OUT, check=True)
    parts = sorted(glob.glob(f"{OUT}/{name}.part*"))
    h = hashlib.sha256()
    for p in parts:
        with open(p, "rb") as f:
            h.update(f.read())
    if h.hexdigest() != digest:
        raise RuntimeError(f"{name}: parts do not add up to the tar")
    with open(PARTS, "a") as f:
        f.write(f"{name}\t{len(parts)}\t{digest}\n")


def recover(st, ledger):
    for p in sorted(glob.glob(f"{OUT}/batch-*.tar")):
        num = int(os.path.basename(p)[6:11])
        if num <= st["last_batch"]:
            continue
        with tarfile.open(p) as t:
            ids = [json.loads(l)["request_identifier"] for l in t.extractfile("receipts-batch.jsonl").read().decode().splitlines() if l]
        record(st, ledger, num, os.path.basename(p), ids, os.path.getsize(p), sha256(p))
        save_state(st)
        log(f"recovered unrecorded {os.path.basename(p)} ({len(ids)} accounts)")
    for p in glob.glob(f"{OUT}/*.tar.tmp"):
        os.remove(p)


def read_new(st):
    """New complete receipt lines past the saved offset: [(rid, line)], new offset."""
    if not os.path.exists(RECEIPTS):
        return [], st["offset"]
    with open(RECEIPTS, "rb") as f:
        f.seek(st["offset"])
        data = f.read()
    end = data.rfind(b"\n") + 1
    out = []
    for line in data[:end].decode().splitlines():
        if line.strip():
            out.append((json.loads(line)["request_identifier"], line))
    return out, st["offset"] + end


def tar_member(t, name, data):
    ti = tarfile.TarInfo(name)
    ti.size, ti.mtime, ti.mode = len(data), int(time.time()), 0o644
    t.addfile(ti, io.BytesIO(data))


def make_batches(st, ledger, pending):
    """pending: [(rid, line)] not yet in the ledger, each with its zip on disk."""
    chunks, cur, est = [], [], 1024 * 3
    for rid, line in pending:
        sz = 512 + (os.path.getsize(f"{DATA}/{zip_path(rid)}") + 511) // 512 * 512 + len(line) + 1
        if cur and est + sz > MAX_TAR - 2_000_000:
            chunks.append(cur); cur, est = [], 1024 * 3
        cur.append((rid, line)); est += sz
    if cur:
        chunks.append(cur)
    for chunk in chunks:
        num = st["last_batch"] + 1
        name = f"batch-{num:05d}.tar"
        tmp, final = f"{OUT}/{name}.tmp", f"{OUT}/{name}"
        with tarfile.open(tmp, "w", format=tarfile.USTAR_FORMAT) as t:
            for rid, _ in chunk:
                tar_member(t, zip_path(rid), open(f"{DATA}/{zip_path(rid)}", "rb").read())
            tar_member(t, "receipts-batch.jsonl", "".join(l + "\n" for _, l in chunk).encode())
        with open(tmp, "rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp, final)
        record(st, ledger, num, name, [r for r, _ in chunk], os.path.getsize(final), sha256(final))
        save_state(st)
        log(f"{name}: {len(chunk)} accounts, {os.path.getsize(final)} bytes")


def jsonl_ids(path):
    if not os.path.exists(path):
        return []
    out = []
    for l in open(path):
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


HIST = []  # (time, answer counts) snapshots for the 15-minute error window
SEEN = {"offset": 0, "got": set(), "ats": [], "first": None}


def write_status(st, captured, progress):
    if os.path.exists(RECEIPTS):  # incremental: only the lines added since the last minute
        with open(RECEIPTS, "rb") as f:
            f.seek(SEEN["offset"]); data = f.read()
        end = data.rfind(b"\n") + 1
        SEEN["offset"] += end
        for l in data[:end].decode().splitlines():
            if l.strip():
                r = json.loads(l)
                SEEN["got"].add(r["request_identifier"]); SEEN["ats"].append(r.get("at", 0))
                SEEN["first"] = SEEN["first"] or r.get("at")
    got = SEEN["got"]
    failed = {r["request_identifier"] for r in jsonl_ids(FAILED)} - got
    cut = time.time() - 900
    SEEN["ats"] = [a for a in SEEN["ats"] if a >= cut]
    recent = SEEN["ats"]
    span = min(900, time.time() - (SEEN["first"] or time.time()))
    lat = progress.get("latency") or {}
    total = lat.get("answers") or {}  # counts since the capture started
    HIST.append((time.time(), dict(total)))
    while len(HIST) > 1 and HIST[1][0] <= time.time() - 900:
        HIST.pop(0)
    base = HIST[0][1] if HIST[0][1].get("200", 0) <= total.get("200", 0) else {}  # {} after a capture restart
    ans = {k: v - base.get(k, 0) for k, v in total.items() if v - base.get(k, 0)}
    doc = {
        "updated_at": now_s(),
        "total": progress.get("total"),
        "captured": len(got),
        "captured_in_data_dir_total": progress.get("finished_total"),
        "failed": len(failed),
        "remaining": progress.get("remaining"),
        "rate_per_hour_15min": round(len(recent) / span * 3600) if span > 60 else None,
        "workers": progress.get("workers"),
        "p50_s": lat.get("p50_s"), "p95_s": lat.get("p95_s"),
        "errors_15min": {"502": ans.get("502", 0), "500": ans.get("500", 0),
                         "other_non_200": {k: v for k, v in ans.items() if k not in ("200", "502", "500")},
                         "refusals_10min": progress.get("refusals_10min")},
        "capture_paused": progress.get("paused"),
        "capture_updated_at": progress.get("updated_at"),
        "last_batch": st["last_batch"], "last_batch_name": f"batch-{st['last_batch']:05d}.tar" if st["last_batch"] else None,
        "batched_accounts": captured,
        "done": os.path.exists(f"{DATA}/DONE"),
    }
    atomic_write(f"{OUT}/STATUS.json", json.dumps(doc, indent=1) + "\n")


def stop_capture(progress):
    pid = progress.get("pid")
    try:
        if pid:
            os.kill(int(pid), signal.SIGTERM)
            log(f"sent SIGTERM to capture pid {pid}")
    except ProcessLookupError:
        pass


def main():
    os.makedirs(OUT, exist_ok=True)
    st, ledger = load_state()
    recover(st, ledger)
    pending = []
    while True:
        new, off = read_new(st)
        seen = {r for r, _ in pending}
        for rid, line in new:
            if rid in ledger or rid in seen:
                continue
            if not os.path.exists(f"{DATA}/{zip_path(rid)}"):
                log(f"receipt without zip, skipped: {rid}")
                continue
            pending.append((rid, line)); seen.add(rid)
        progress = json.load(open(PROGRESS)) if os.path.exists(PROGRESS) else {}
        finished = progress.get("remaining") == 0 and progress.get("total")
        if finished and not os.path.exists(f"{DATA}/DONE"):
            open(f"{DATA}/DONE", "w").write(now_s() + "\n")
            log("capture reports nothing remaining: DONE")
            stop_capture(progress)
        if pending and (len(pending) >= MAX_PENDING or time.time() - st["last_batch_at"] >= MAX_AGE or finished):
            make_batches(st, ledger, pending)
            pending = []
        # the offset only moves past receipts that are in a batch or were dropped as duplicates
        if not pending:
            st["offset"] = off
            save_state(st)
        write_status(st, len(ledger), progress)
        time.sleep(60)


if __name__ == "__main__":
    main()
