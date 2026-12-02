#!/usr/bin/env python3
"""Bexar stage-1 incremental conversion runner (transform + validate while captures run).

Picks up FINISHED capture items only (each capture's own done marker: a Tax Office READY
receipt line, a BCAD `captured` receipt line whose ZIP was renamed into place, or a permit
track's prepared ZIP built after its capture reports complete), transforms each with Elephant
CLI 2 (build 94db3af, `--offline`: the transform needs no network), validates every batch with
one ONLINE `elephant-cli validate` (it fetches the live lexicon manifest), and writes

  ~/bexar-data/converted/<track>/props/<shard>/<id>.zip  valid property output (data/*.json)
  ~/bexar-data/converted/<track>/invalid/<id>.zip       output that failed validation (kept)
  ~/bexar-data/converted/<track>/ledger.jsonl          one line per finished item (resume key)
  ~/bexar-data/converted/<track>/errors.jsonl          every validation / transform error
  ~/bexar-data/converted/<track>/HALTED.json           written when errors exceed 0.1 %
  ~/bexar-data/converted/progress.json                 per-track progress, every 60 s

Capture folders are only read. Every child process inherits the runner's `nice` level.

Tracks (priority order): tax-office, bcad, sa-permits, city-permits. Clerk is not converted.

  tax-office  2003-2020 Tax records only (Utku's decision: the merge attaches them to BCAD's
              property record). Seed = the published Atlas seed for accounts in Atlas, else
              the BCAD account-list seed taken from the converted BCAD output (so the seed,
              hence the property CID, equals BCAD's). Validation stand-in property: the
              published County property record, else BCAD's converted property. The stand-in
              and the County root are removed after validation; the output keeps tax_<year>
              files + the Seed group, and the ledger line is the key (id, seed, years, source).
  bcad        Capture ZIP with the account-list seed swapped for the published seed for the
              709,970 accounts in Atlas (same records as bcad/scripts/swap_seeds.py), then the
              BCAD county scripts. Only `captured` receipts are converted; 2027-only accounts
              are not captured by the full run and are left for later.
  sa-permits, city-permits
              After the capture's progress.json says complete, `tracks/<track>/build` runs
              once (dedupe, link, prepared ZIPs); each prepared ZIP is then converted by
              `tracks/<track>/convert_one` (handler transform, Seed group, permit-number step).

Usage
  convert.py run   [--workers N] [--batch B] [--tracks a,b] [--exit-when-done]
  convert.py bench --track T --items N --workers 1,2,4,8      (writes to _work/bench, not to output)
"""
import argparse, collections, concurrent.futures as cf, csv, gzip, hashlib, io, json, os, re, shutil
import signal, sqlite3, subprocess, sys, time, urllib.request, zipfile

HOME = os.path.expanduser("~")
DATA = os.path.join(HOME, "bexar-data")
OUT = os.environ.get("BEXAR_CONVERT_OUT") or os.path.join(DATA, "converted")
WORK = os.path.join(DATA, "converted", "_work")
CLI = os.path.join(DATA, "bin", "elephant-cli")
CLI_BUILD = "94db3af645d575a43462f3249978415585a271f0"
CLI_SHA256 = "fb69fd588b09d729613ec6f1040ffd36284803bf018913e5c0cd081259edaf1b"  # Linux build of 94db3af (Atlas-pinned tarball sha256 bf795fcd...); laptop pin b02756b6... is the macOS binary
MANIFEST_URL = "https://lexicon.elephant.xyz/api/manifest"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # bexar-convert/
PUBDB = os.path.join(WORK, "published.sqlite")
LEVYDB = os.path.join(WORK, "levy.sqlite")  # levy(id, source_http_request, page, page_sha256, levy_text)
SCRIPTS = {"tax-office": os.path.join(ROOT, "transforms", "tax-office.scripts.zip"),
           "bcad": os.path.join(ROOT, "transforms", "bcad.scripts.zip")}
TRACKS = ["tax-office", "bcad", "sa-permits", "city-permits"]
COUNTY_ROOT = "bafkreia6tjziby3upxmidymud5iusd32urrztslgrudkwysc7ydmxoekuq.json"
SEED_ROOT = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu.json"
ERROR_LIMIT = 0.001          # stop a track when errors > 0.1 % of attempted (min base 1000)
ERROR_BASE = 1000
START, END = "<!-- ACT: Start Content -->", "<!-- ACT: End Content -->"


def now():
    return time.time()


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t if t is not None else now()))


def shard(rid):
    return rid[-3:].rjust(3, "0")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_json(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return default


def write_json_atomic(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, p)


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


# ======================================================================= worker side
_db = None


def pub(rid):
    """Published seed + stand-in property for one BCAD id, or None."""
    global _db
    if _db is None:
        _db = sqlite3.connect(f"file:{PUBDB}?mode=ro", uri=True, check_same_thread=False)
    r = _db.execute("SELECT property_cid, parcel, address, property FROM pub WHERE id=?", (rid,)).fetchone()
    if not r:
        return None
    return {"property_cid": r[0], "parcel": json.loads(r[1]), "address": json.loads(r[2]), "property": json.loads(r[3])}


CLI_ENV = {**os.environ, "TOKIO_WORKER_THREADS": "1", "RAYON_NUM_THREADS": "1"}  # one core per CLI call
CLI_ENV.pop("ELEPHANT_OFFLINE", None)
CLI_ENV.pop("ELEPHANT_SCHEMA_MANIFEST_URL", None)

# Lexicon manifest handling.
#  * transform: `--offline` reads <schema-cache>/manifest.json and the cached schemas and fetches
#    nothing. The runner gives it a PRIVATE pinned copy (PINNED_CACHE, manifest sha256 =
#    PINNED_MANIFEST_SHA256, made read-only), so neither a lexicon outage nor another CLI rewriting
#    the shared ~/.elephant-cli cache can break a transform.
#  * validate: ONLINE (live manifest) into a per-worker cache, so the live lexicon is still checked.
#  * Any network failure reaching the lexicon is a retry with backoff, never a validation error.
PINNED_MANIFEST_SHA256 = "7084b9334e66eb525d729e2d399f7216960abf30900081aaed194210be760640"
PINNED_CACHE = os.path.join(WORK, "schema-cache-pinned")
LIVE_CACHE_ROOT = os.path.join(WORK, "schema-cache-live")
TRANSFORM_ENV = {**CLI_ENV, "ELEPHANT_SCHEMA_CACHE_DIR": PINNED_CACHE, "ELEPHANT_OFFLINE": "1"}
NET_RE = re.compile(r"Failed to load schema manifest|Elephant Network|Failed to (fetch|load|download|get) schema"
                    r"|error sending request|http status: ?5\d\d|status code:? ?5\d\d|connection (refused|reset|closed)"
                    r"|operation timed out|request timed out|dns error|tcp connect error|failed to lookup address", re.I)


class NetworkError(Exception):
    pass


def pin_cache():
    """Create (once) and check the private pinned schema cache used by every transform."""
    man = os.path.join(PINNED_CACHE, "manifest.json")
    if not os.path.exists(man):
        src_man = os.path.join(WORK, "lexicon", "manifest.json")
        if sha256_file(src_man) != PINNED_MANIFEST_SHA256:
            raise SystemExit("pinned manifest copy does not match its sha256")
        tmp = PINNED_CACHE + ".tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        shared = os.path.join(HOME, ".elephant-cli", "schema-cache")
        for f in os.listdir(shared):
            if f.startswith("bafk") and f.endswith(".json"):
                shutil.copy2(os.path.join(shared, f), tmp)
        shutil.copy2(src_man, os.path.join(tmp, "manifest.json"))
        for f in os.listdir(tmp):
            os.chmod(os.path.join(tmp, f), 0o444)
        os.replace(tmp, PINNED_CACHE)
    if sha256_file(man) != PINNED_MANIFEST_SHA256:
        raise SystemExit(f"{man} sha256 differs from the pinned {PINNED_MANIFEST_SHA256}")
    want = {v["ipfsCid"] for v in json.load(open(man)).values()}
    missing = [c for c in want if not os.path.exists(os.path.join(PINNED_CACHE, c + ".json"))]
    return missing


def live_cache():
    d = os.path.join(LIVE_CACHE_ROOT, f"w{os.getpid()}")
    if not os.path.isdir(d):
        tmp = d + ".tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(PINNED_CACHE, tmp)
        for f in os.listdir(tmp):
            os.chmod(os.path.join(tmp, f), 0o644)
        os.replace(tmp, d)
    return d


def run_cli(args, timeout=300):
    """transform runs offline on the pinned cache; everything else (validate) online on a live cache."""
    env = TRANSFORM_ENV if "transform" in args else {**CLI_ENV, "ELEPHANT_SCHEMA_CACHE_DIR": live_cache()}
    args = [a for a in args if a != "--offline"] + (["--offline"] if "transform" in args else [])
    return subprocess.run([CLI] + args, capture_output=True, text=True, timeout=timeout, env=env)


def unzip_data(zpath, dest):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            if n.startswith("data/") and not n.endswith("/"):
                with open(os.path.join(dest, n[5:]), "wb") as f:
                    f.write(z.read(n))


def trim_act(html):
    i, j = html.find(START), html.find(END)
    if i < 0 or j <= i or not html[i + len(START):j].strip():
        return None
    m = re.search(r"<title>.*?</title>", html, re.S)
    title = m.group(0) if m else "<title></title>"
    return "<!doctype html><html><head>" + title + "</head><body>" + html[i:j + len(END)] + "</body></html>"


class PageChanged(Exception):
    pass


def transform_tax(item, stage):
    rid = item["id"]
    d = os.path.join(stage, rid)
    with gzip.open(os.path.join(DATA, "tax-office", item["page"])) as g:
        raw = g.read()
    h = hashlib.sha256(raw).hexdigest()
    match = [c for c in item["receipts"] if c["sha256"] == h]
    if not match:
        raise PageChanged("page on disk matches no READY receipt yet (being re-captured)")
    rec = sorted(match, key=lambda c: c.get("fetched_at") or "")[-1]
    item["sha256"], item["fetched_at"], item["source_http_request"] = rec["sha256"], rec.get("fetched_at"), rec["source_http_request"]
    tr = trim_act(raw.decode("utf-8", "replace"))
    if tr is None:
        raise RuntimeError("ACT content container missing")
    if item["seed"] == "published":
        p = pub(rid)
        parcel, address, stand_in = p["parcel"], p["address"], p["property"]
        key_extra = {"published_property_cid": p["property_cid"]}
    else:  # BCAD-only account: BCAD's converted seed + property
        bz = os.path.join(OUT, "bcad", "props", shard(rid), rid + ".zip")
        with zipfile.ZipFile(bz) as z:
            parcel, address, stand_in = (json.loads(z.read("data/" + f)) for f in ("parcel.json", "address.json", "property.json"))
        key_extra = {"bcad_output": os.path.relpath(bz, OUT)}
    inz = os.path.join(stage, f"{rid}.in.zip")
    with zipfile.ZipFile(inz, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("input.json", json.dumps({"levy": {"source_http_request": item["source_http_request"], "response": tr}}))
        z.writestr("parcel.json", json.dumps(parcel))
        z.writestr("address.json", json.dumps(address))
    outz = os.path.join(stage, f"{rid}.out.zip")
    p = run_cli(["--offline", "transform", "--input-zip", inz, "--scripts-zip", SCRIPTS["tax-office"], "--output-zip", outz])
    if p.returncode != 0:
        msg = ("transform exit %d: " % p.returncode) + (p.stderr or p.stdout)[-300:]
        raise (NetworkError if NET_RE.search(msg) else RuntimeError)(msg)
    unzip_data(outz, d)
    os.remove(inz); os.remove(outz)
    with open(os.path.join(d, "property.json"), "w") as f:   # validation stand-in, removed after validation
        json.dump(stand_in, f)
    years = sorted(int(f[4:8]) for f in os.listdir(d) if re.fullmatch(r"tax_\d{4}\.json", f))
    return {"tax_years": years, "page_sha256": item["sha256"], "fetched_at": item["fetched_at"],
            "source_http_request": item["source_http_request"], **key_extra}


def finalize_tax(d):
    """Keep only the Tax records and the Seed group (drop the stand-in property and County root)."""
    root = read_json(os.path.join(d, COUNTY_ROOT), {})
    for f in os.listdir(d):
        if f == "property.json" or f == COUNTY_ROOT or (f.startswith("relationship_property") and not f.startswith("relationship_property_tax")):
            os.remove(os.path.join(d, f))
    # property -> tax edges stay (their `from` is ./property.json, i.e. BCAD's property at merge time)
    return {"county_root_keys": sorted(root.get("relationships", {}))}


_levy = None


def levy(rid):
    """The Tax Office levy text of one account (from the laptop's levy.jsonl.gz), or None."""
    global _levy
    if _levy is None:
        _levy = sqlite3.connect(f"file:{LEVYDB}?mode=ro", uri=True, check_same_thread=False)
    r = _levy.execute("SELECT source_http_request, page, page_sha256, levy_text FROM levy WHERE id=?", (rid,)).fetchone()
    return None if not r else {"source_http_request": json.loads(r[0]), "page": r[1], "page_sha256": r[2], "levy_text": r[3]}


def transform_bcad(item, stage):
    rid = item["id"]
    d = os.path.join(stage, rid)
    src = os.path.join(DATA, "bcad", "captures", shard(rid), f"{rid}.zip")
    extra = {}
    p = None
    if item["seed"] == "published":
        p = pub(rid)
        if str(p["parcel"]["parcel_identifier"]) != rid:
            raise RuntimeError(f"published seed names parcel {p['parcel']['parcel_identifier']}")
        extra["published_property_cid"] = p["property_cid"]
    inz = os.path.join(stage, f"{rid}.in.zip")
    with zipfile.ZipFile(src) as s, zipfile.ZipFile(inz, "w", zipfile.ZIP_DEFLATED) as z:
        for n in s.namelist():
            if p and n == "parcel.json":
                z.writestr(n, json.dumps(p["parcel"]))
            elif p and n == "address.json":
                z.writestr(n, json.dumps(p["address"]))
            elif n == f"{rid}.json":
                doc = json.loads(s.read(n))
                if any(k.startswith("rate_") for k in doc):
                    lv = levy(rid)
                    if lv:
                        doc["taxoffice_levy"] = {k: lv[k] for k in ("source_http_request", "page_sha256", "levy_text")}
                        extra["levy"] = {"state": "attached", "page": lv["page"], "page_sha256": lv["page_sha256"]}
                    else:
                        extra["levy"] = {"state": "no-page"}
                else:
                    extra["levy"] = {"state": "full-mode"}
                z.writestr(n, json.dumps(doc))
            else:
                z.writestr(n, s.read(n))
    outz = os.path.join(stage, f"{rid}.out.zip")
    r = run_cli(["--offline", "transform", "--input-zip", inz, "--scripts-zip", SCRIPTS["bcad"], "--output-zip", outz])
    if r.returncode != 0:
        msg = ("transform exit %d: " % r.returncode) + (r.stderr or r.stdout)[-300:]
        raise (NetworkError if NET_RE.search(msg) else RuntimeError)(msg)
    unzip_data(outz, d)
    os.remove(inz)
    os.remove(outz)
    extra["files"] = len(os.listdir(d))
    return extra


def transform_permit(track, item, stage):
    d = os.path.join(stage, item["id"])
    r = subprocess.run([os.path.join(ROOT, "tracks", track, "convert_one"), item["zip"], d],
                       capture_output=True, text=True, timeout=600, env=TRANSFORM_ENV)
    if r.returncode != 0:
        msg = ("convert_one exit %d: " % r.returncode) + (r.stderr or r.stdout)[-300:]
        raise (NetworkError if NET_RE.search(msg) else RuntimeError)(msg)
    return {"files": len(os.listdir(d))}


def validate_dir(path, csv_path):
    r = run_cli(["validate", path, "--output-csv", csv_path], timeout=1800)
    rows = []
    if os.path.exists(csv_path):
        with open(csv_path, newline="") as f:
            rows = list(csv.DictReader(f))
    return r.returncode, rows, (r.stderr or "")[-500:]


def process_batch(track, items, stage):
    """Transform every item, validate the batch once (online), move results. Runs in a worker."""
    os.makedirs(stage, exist_ok=True)
    res = {}
    for it in items:
        t = now()
        try:
            if track == "tax-office":
                extra = transform_tax(it, stage)
            elif track == "bcad":
                extra = transform_bcad(it, stage)
            else:
                extra = transform_permit(track, it, stage)
            res[it["id"]] = {"status": "transformed", "transform_s": round(now() - t, 4), **extra}
        except PageChanged as e:
            shutil.rmtree(os.path.join(stage, it["id"]), ignore_errors=True)
            res[it["id"]] = {"status": "requeue", "error": str(e)}
        except NetworkError as e:
            shutil.rmtree(stage, ignore_errors=True)
            return {"retry": True, "network": True, "reason": "transform: " + str(e)[-300:]}
        except Exception as e:
            shutil.rmtree(os.path.join(stage, it["id"]), ignore_errors=True)
            res[it["id"]] = {"status": "transform_failed", "transform_s": round(now() - t, 4), "error": str(e)[-400:]}
    vdir = os.path.join(stage, "v")
    os.makedirs(vdir, exist_ok=True)
    ok_ids = [i for i, r in res.items() if r["status"] == "transformed"]
    for i in ok_ids:
        os.rename(os.path.join(stage, i), os.path.join(vdir, i))
    t = now()
    errs = collections.defaultdict(list)
    if ok_ids:
        code, rows, stderr = validate_dir(vdir, os.path.join(stage, "errors.csv"))
        net = [r.get("error_message", "") for r in rows if NET_RE.search(r.get("error_message") or "")]
        if net or (code == 2 and NET_RE.search(stderr)):
            # The lexicon could not be reached: not a data error. Retry the whole batch later.
            shutil.rmtree(stage, ignore_errors=True)
            return {"retry": True, "network": True, "reason": "validate: " + (net[0] if net else stderr)[-300:]}
        if code == 2:
            # A property that cannot be checked, or no network: check each property alone.
            for i in ok_ids:
                c1, r1, e1 = validate_dir(os.path.join(vdir, i), os.path.join(stage, f"errors-{i}.csv"))
                if (c1 == 2 and NET_RE.search(e1)) or any(NET_RE.search(x.get("error_message") or "") for x in r1):
                    shutil.rmtree(stage, ignore_errors=True)
                    return {"retry": True, "network": True, "reason": "validate: " + e1[-300:]}
                if c1 == 2:
                    errs[i].append({"error_path": "", "error_message": "validate could not check property: " + e1[-300:]})
                for row in r1:
                    errs[i].append(row)
            if all(errs.get(i) and errs[i][0]["error_message"].startswith("validate could not") for i in ok_ids):
                shutil.rmtree(stage, ignore_errors=True)
                return {"retry": True, "reason": "validate exit 2 for every property: " + stderr[-300:]}
        else:
            for row in rows:
                errs[os.path.basename(os.path.normpath(row.get("property_cid") or ""))].append(row)
    validate_s = now() - t
    per = validate_s / max(1, len(ok_ids))
    for i in ok_ids:
        r = res[i]
        r["validate_s"] = round(per, 4)
        src = os.path.join(vdir, i)
        if errs.get(i):
            r["status"] = "invalid"
            r["errors"] = [{k: (v or "")[:300] for k, v in e.items() if k in ("file_path", "error_path", "error_message", "currentValue")}
                           for e in errs[i][:50]]
            r["error_rows"] = len(errs[i])
            dst = os.path.join(OUT, track, "invalid", i)
        else:
            r["status"] = "valid"
            if track == "tax-office":
                r.update(finalize_tax(src))
            dst = os.path.join(OUT, track, "props", shard(i) if track in ("tax-office", "bcad") else "", i)
        # One ZIP per property (data/*.json, the transform-output layout `validate`, `hash` and the
        # merge read): loose files would take a 4 KB block each (~630 GB for BCAD).
        dst += ".zip"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(os.listdir(src)):
                z.write(os.path.join(src, f), "data/" + f)
        os.replace(tmp, dst)
        shutil.rmtree(src)
    shutil.rmtree(stage, ignore_errors=True)
    return {"retry": False, "results": res, "validate_s": round(validate_s, 3), "n": len(items)}


# ======================================================================= main side
class Track:
    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(OUT, name)
        os.makedirs(self.dir, exist_ok=True)
        self.ledger_path = os.path.join(self.dir, "ledger.jsonl")
        self.done = {}                 # id -> status
        self.err_rows = {}             # id -> validation error rows of its latest attempt
        self.counts = collections.Counter()
        self.error_rows = 0
        if os.path.exists(self.ledger_path):
            with open(self.ledger_path) as f:
                for line in f:
                    if line.endswith("\n"):
                        r = json.loads(line)
                        self._count(r)
        self.ledger = open(self.ledger_path, "a", buffering=1)
        self.errors = open(os.path.join(self.dir, "errors.jsonl"), "a", buffering=1)
        self.pending = collections.OrderedDict()   # id -> item (ready to convert)
        self.waiting_dep = {}                      # id -> item (needs another track first)
        self.in_flight = set()
        self.recent = collections.deque()          # (t, n_items) finished
        self.item_s = collections.deque(maxlen=5000)  # per-item transform+validate seconds
        self.transform_s = collections.deque(maxlen=5000)
        self.started = now()
        self.run_done = 0
        self.capture = {}
        self.first_pending_at = None
        self.retry_after = 0
        self.halted = read_json(os.path.join(self.dir, "HALTED.json"))
        self.later = {}                            # id -> (not before, item): page being re-captured
        self.note = None

    def _count(self, r):
        if r["status"] == "requeued":   # take the item out of every count; it is converted again
            prev = self.done.pop(r["id"], None)
            if prev:
                self.counts[prev] -= 1
            self.error_rows -= self.err_rows.pop(r["id"], 0)
            return
        prev = self.done.get(r["id"])
        if prev:
            self.counts[prev] -= 1
        self.done[r["id"]] = r["status"]
        self.counts[r["status"]] += 1
        self.error_rows += r.get("error_rows", 0) - self.err_rows.get(r["id"], 0)
        if r.get("error_rows"):
            self.err_rows[r["id"]] = r["error_rows"]
        else:
            self.err_rows.pop(r["id"], None)

    def record(self, rid, r):
        line = {"id": rid, **{k: v for k, v in r.items() if k != "errors"}, "at": iso()}
        self.ledger.write(json.dumps(line) + "\n")
        self._count(line)
        for e in r.get("errors", []) or ([{"error_message": r["error"]}] if r.get("error") else []):
            self.errors.write(json.dumps({"id": rid, "status": r["status"], **e, "at": iso()}) + "\n")

    def requeue(self, ids, reason):
        """Put failed items back through conversion: ledger line `requeued`, their error lines moved
        to errors-requeued.jsonl, their invalid ZIP removed. Returns the ids actually requeued."""
        # Failed items, and valid ones an operator lists for reconversion after a converter fix
        # (the new output replaces the old ZIP); skipped items (no account, ...) are not requeued.
        ids = [i for i in ids if self.done.get(i) in ("invalid", "transform_failed", "valid")]
        if not ids:
            return []
        for i in ids:
            self.ledger.write(json.dumps({"id": i, "status": "requeued", "reason": reason, "at": iso()}) + "\n")
            self._count({"id": i, "status": "requeued"})
            z = os.path.join(self.dir, "invalid", i + ".zip")
            if os.path.exists(z):
                os.remove(z)
        ep = os.path.join(self.dir, "errors.jsonl")
        self.errors.close()
        keep, moved = [], []
        for line in open(ep):
            (moved if json.loads(line)["id"] in set(ids) else keep).append(line)
        with open(os.path.join(self.dir, "errors-requeued.jsonl"), "a") as f:
            f.writelines(json.dumps({**json.loads(l), "requeued_at": iso(), "reason": reason}) + "\n" for l in moved)
        with open(ep + ".tmp", "w") as f:
            f.writelines(keep)
        os.replace(ep + ".tmp", ep)
        self.errors = open(ep, "a", buffering=1)
        return ids

    def attempted(self):
        return self.counts["valid"] + self.counts["invalid"] + self.counts["transform_failed"]

    def n_errors(self):
        return self.counts["invalid"] + self.counts["transform_failed"]

    def check_halt(self):
        if self.halted:
            return
        e, a = self.n_errors(), self.attempted()
        if e > ERROR_LIMIT * max(a, ERROR_BASE):
            self.halted = {"at": iso(), "errors": e, "attempted": a, "rate": round(e / max(a, 1), 5),
                           "reason": f"errors {e} exceed 0.1% of max(attempted {a}, {ERROR_BASE})",
                           "resume": "fix the cause, delete HALTED.json, restart the runner"}
            write_json_atomic(os.path.join(self.dir, "HALTED.json"), self.halted)
            log(f"{self.name}: HALTED {self.halted['reason']}")


class Receipts:
    """Incremental reader of append-only JSONL files: only complete lines are returned."""
    def __init__(self):
        self.pos = {}

    def new_lines(self, path):
        try:
            size = os.path.getsize(path)
        except OSError:
            return []
        p = self.pos.get(path, 0)
        if size <= p:
            return []
        with open(path, "rb") as f:
            f.seek(p)
            buf = f.read(size - p)
        cut = buf.rfind(b"\n")
        if cut < 0:
            return []
        self.pos[path] = p + cut + 1
        out = []
        for line in buf[:cut + 1].splitlines():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
        return out


LOG = None


def log(msg):
    LOG.write(f"{iso()} {msg}\n")
    LOG.flush()


class Runner:
    def __init__(self, args):
        self.args = args
        self.tracks = {t: Track(t) for t in args.tracks}
        self.rd = Receipts()
        db = sqlite3.connect(f"file:{PUBDB}?mode=ro", uri=True)
        self.pub_ids = {r[0] for r in db.execute("SELECT id FROM pub")}
        db.close()
        self.batch_seq = 0
        # Permits publication prep: once BOTH permit tracks are done, build the final
        # Property Improvement archive and tables ONCE (publish/finalize_pi.py), then stop there.
        self.pi_out = os.path.join(OUT, "publish", "property_improvement")
        self.pi = {"state": "waiting_for_permit_tracks"}
        if os.path.exists(os.path.join(self.pi_out, "READY.json")):
            self.pi = {"state": "ready", "report": os.path.join(self.pi_out, "READY.json")}
        elif os.path.exists(os.path.join(self.pi_out, "FAILED.json")):
            self.pi = {"state": "failed", "report": os.path.join(self.pi_out, "FAILED.json")}
        self.pi_proc = None
        self.net = {"delay": 0, "until": 0, "batches_retried": 0, "items_requeued": 0, "by_track": {},
                    "last_error": None, "last_at": None, "recent": collections.deque(maxlen=10000)}
        self.manifest = {}
        self.stop = False
        self.tax_status = {}     # tax-office id -> last receipt status
        self.tax_cands = {}
        self.tax_page = {}      # tax-office id -> every READY receipt (shared by the queued item)
        self.bcad_seen = set()
        self.bcad_receipt = {}

    # ---------------- discovery (finished capture items only)
    def discover_tax(self, T):
        cap = read_json(os.path.join(DATA, "tax-office", "progress.json"), {})
        rdir = os.path.join(DATA, "tax-office", "receipts")
        for fn in sorted(os.listdir(rdir)):
            if not fn.endswith(".jsonl"):
                continue
            for r in self.rd.new_lines(os.path.join(rdir, fn)):
                rid = str(r.get("prop_id"))
                st = r.get("status")
                if st == "READY":
                    self.tax_page[rid] = r["page"]
                    self.tax_cands.setdefault(rid, []).append(
                        {"sha256": r.get("sha256"), "fetched_at": r.get("fetched_at"), "source_http_request": r["source_http_request"]})
                if self.tax_status.get(rid) == "READY" and st != "READY":
                    continue
                self.tax_status[rid] = st
                if rid in T.in_flight or (rid in T.done and not (st == "READY" and T.done[rid] == "skipped_no_account")):
                    continue
                if st == "READY":
                    if rid not in T.pending and rid not in T.waiting_dep and rid not in T.later:
                        it = {"id": rid, "page": r["page"], "receipts": self.tax_cands[rid],
                              "seed": "published" if rid in self.pub_ids else "bcad"}
                        (T.pending if it["seed"] == "published" else T.waiting_dep)[rid] = it
                elif st == "NO_ACCOUNT":
                    T.record(rid, {"status": "skipped_no_account"})
        # BCAD-only accounts wait for BCAD's converted seed + property
        bcad = self.tracks.get("bcad")
        if bcad:
            for rid in [i for i in T.waiting_dep if bcad.done.get(i) == "valid" and i not in T.done]:
                T.pending[rid] = T.waiting_dep.pop(rid)
        ready = sum(1 for s in self.tax_status.values() if s in ("READY", "NO_ACCOUNT"))
        total = cap.get("account_list", {}).get("accounts_known") or cap.get("expected_total")
        T.capture = {"state": cap.get("state"), "finished": cap.get("state") == "finished",
                     "pid_alive": pid_alive(cap.get("pid", 0)), "captured": ready, "total": total,
                     "remaining": cap.get("remaining"), "rate_per_hour": cap.get("rate_per_hour"),
                     "eta_hours": cap.get("eta_hours_known"), "updated_at": cap.get("updated_at")}
        T.waiting_note = {"waiting_for_bcad_conversion": len(T.waiting_dep)}

    def discover_bcad(self, T):
        cap = read_json(os.path.join(DATA, "bcad", "progress.json"), {})
        for r in self.rd.new_lines(os.path.join(DATA, "bcad", "receipts.jsonl")):
            if r.get("status") != "captured":
                continue
            rid = str(r["request_identifier"])
            self.bcad_seen.add(rid)
            self.bcad_receipt[rid] = (r.get("years"), r.get("sha256"))
            if rid in T.done or rid in T.in_flight or rid in T.pending:
                continue
            if not os.path.exists(os.path.join(DATA, "bcad", "captures", shard(rid), f"{rid}.zip")):
                continue
            T.pending[rid] = {"id": rid, "seed": "published" if rid in self.pub_ids else "account-list",
                              "years": r.get("years"), "capture_sha256": r.get("sha256")}
        finished = (cap.get("remaining") == 0) and not pid_alive(cap.get("pid", 0))
        T.capture = {"state": "finished" if finished else ("running" if pid_alive(cap.get("pid", 0)) else "stopped"),
                     "finished": finished, "pid_alive": pid_alive(cap.get("pid", 0)), "captured": len(self.bcad_seen),
                     "total": cap.get("total"), "remaining": cap.get("remaining"), "failed": cap.get("failed"),
                     "no_roll": cap.get("no_roll"), "rate_per_hour": cap.get("rate_per_hour_15min"),
                     "eta_hours": cap.get("eta_hours"), "updated_at": cap.get("updated_at")}

    def discover_permit(self, T):
        cap = read_json(os.path.join(DATA, T.name, "progress.json"), {})
        complete = bool(cap.get("complete"))
        T.capture = {"state": "finished" if complete else ("running" if pid_alive(cap.get("pid", 0)) else "stopped"),
                     "finished": complete, "pid_alive": pid_alive(cap.get("pid", 0)),
                     "eta_hours": cap.get("eta_hours"), "updated_at": cap.get("updated_at"),
                     **{k: cap.get(k) for k in ("done", "remaining", "rows_captured", "guids_known", "phase") if k in cap}}
        tdir = os.path.join(ROOT, "tracks", T.name)
        wdir = os.path.join(WORK, T.name)
        marker = os.path.join(wdir, "build.done.json")
        if not complete:
            T.note = "waiting for capture to finish (build runs once on the complete capture)"
            return
        if not (os.access(os.path.join(tdir, "build"), os.X_OK) and os.access(os.path.join(tdir, "convert_one"), os.X_OK)):
            T.note = f"blocked: adapter missing ({tdir}/build, convert_one)"
            return
        if not os.path.exists(marker):
            if getattr(T, "build_failed", 0) >= 3:
                T.note = f"blocked: build failed 3 times (see {wdir}/build.log)"
                return
            if getattr(T, "build_proc", None) is None:
                os.makedirs(wdir, exist_ok=True)
                T.build_log = open(os.path.join(wdir, "build.log"), "a")
                T.build_t0 = now()
                T.build_proc = subprocess.Popen([os.path.join(tdir, "build"), os.path.join(DATA, T.name), wdir],
                                                stdout=subprocess.PIPE, stderr=T.build_log, text=True)
                log(f"{T.name}: build started pid {T.build_proc.pid}")
                T.note = "build running"
                return
            if T.build_proc.poll() is None:
                T.note = f"build running ({int(now() - T.build_t0)} s)"
                return
            outp = T.build_proc.stdout.read()
            code = T.build_proc.returncode
            T.build_proc = None
            if code != 0:
                T.note = f"blocked: build exit {code} (see {wdir}/build.log)"
                log(f"{T.name}: build failed exit {code}")
                T.build_failed = getattr(T, "build_failed", 0) + 1
                return
            write_json_atomic(marker, {"at": iso(), "seconds": round(now() - T.build_t0, 1),
                                       "summary": outp.strip().splitlines()[-1] if outp.strip() else None,
                                       "capture_progress_updated_at": cap.get("updated_at")})
            log(f"{T.name}: build done {outp.strip()[-300:]}")
        T.note = None
        pdir = os.path.join(wdir, "prepared")
        for fn in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
            if fn.endswith(".zip"):
                rid = fn[:-4]
                if rid not in T.done and rid not in T.in_flight and rid not in T.pending:
                    T.pending[rid] = {"id": rid, "zip": os.path.join(pdir, fn)}
        T.capture["prepared"] = len([f for f in os.listdir(pdir) if f.endswith(".zip")]) if os.path.isdir(pdir) else 0

    def requeue_file(self, T):
        f = os.path.join(T.dir, "requeue.txt")
        if not os.path.exists(f):
            return
        lines = [l.split("#")[0].strip() for l in open(f)]
        ids = [l for l in lines if l]
        reason = next((l[1:].strip() for l in open(f) if l.startswith("#")), "requeue.txt")
        done = T.requeue(ids, reason)
        for rid in done:
            if T.name == "bcad":
                yrs, sha = self.bcad_receipt.get(rid, (None, None))
                T.pending[rid] = {"id": rid, "seed": "published" if rid in self.pub_ids else "account-list",
                                  "years": yrs, "capture_sha256": sha}
            elif T.name == "tax-office" and rid in self.tax_cands:
                T.pending[rid] = {"id": rid, "page": self.tax_page[rid], "receipts": self.tax_cands[rid],
                                  "seed": "published" if rid in self.pub_ids else "bcad"}
            else:
                z = os.path.join(WORK, T.name, "prepared", rid + ".zip")
                T.pending[rid] = {"id": rid, "zip": z}
        os.rename(f, os.path.join(T.dir, f"requeue.done-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.txt"))
        log(f"{T.name}: requeued {len(done)} of {len(ids)} listed ({reason}); skipped (not failed): "
            f"{sorted(set(ids) - set(done))[:20]}")
        if T.pending and T.first_pending_at is None:
            T.first_pending_at = now()

    def discover(self):
        for name, T in self.tracks.items():
            for rid, (t, it) in list(T.later.items()):
                if now() >= t:
                    del T.later[rid]
                    T.pending[rid] = it
            try:
                {"tax-office": self.discover_tax, "bcad": self.discover_bcad}.get(name, self.discover_permit)(T)
            except Exception as e:
                log(f"{name}: discover error {e!r}")
            try:
                self.requeue_file(T)
            except Exception as e:
                log(f"{name}: requeue error {e!r}")
            if T.pending and T.first_pending_at is None:
                T.first_pending_at = now()

    # ---------------- scheduling
    def next_batch(self):
        if now() < self.net["until"]:
            return None, None
        for name in TRACKS:
            T = self.tracks.get(name)
            if not T or T.halted or not T.pending or now() < T.retry_after:
                continue
            full = len(T.pending) >= self.args.batch
            old = T.first_pending_at and now() - T.first_pending_at > 60
            if full or old or T.capture.get("finished"):
                items = []
                while T.pending and len(items) < self.args.batch:
                    rid, it = T.pending.popitem(last=False)
                    items.append(it)
                    T.in_flight.add(rid)
                T.first_pending_at = now() if T.pending else None
                self.batch_seq += 1
                return T, items
        return None, None

    def finish(self, T, items, res):
        for it in items:
            T.in_flight.discard(it["id"])
        if res.get("retry") and res.get("network"):
            for it in reversed(items):
                T.pending[it["id"]] = it
                T.pending.move_to_end(it["id"], last=False)
            n = self.net
            if now() >= n["until"] or not n["delay"]:   # a new failure after the last wait (or after a reset)
                n["delay"] = 30 if not n["delay"] else min(600, n["delay"] * 2)
                n["until"] = now() + n["delay"]
            n["batches_retried"] += 1
            n["items_requeued"] += len(items)
            n["by_track"][T.name] = n["by_track"].get(T.name, 0) + len(items)
            n["last_error"], n["last_at"] = res.get("reason"), iso()
            n["recent"].append(now())
            log(f"{T.name}: lexicon unreachable, batch of {len(items)} requeued; backoff {n['delay']} s: {res.get('reason')}")
            return
        if self.net["delay"] and not res.get("retry"):
            log(f"lexicon reachable again after {self.net['delay']} s backoff")
            self.net["delay"] = 0
            self.net["until"] = 0
        if res.get("retry"):
            for it in items:
                T.pending[it["id"]] = it
            T.retry_after = now() + 120
            log(f"{T.name}: batch retry in 120 s: {res.get('reason')}")
            return
        t = now()
        n = 0
        byid = {i["id"]: i for i in items}
        for rid, r in res["results"].items():
            it = byid[rid]
            if r["status"] == "requeue":
                T.later[rid] = (now() + 300, it)
                continue
            if T.name == "tax-office":
                r.update({"seed": it["seed"], "page": it["page"]})
            elif T.name == "bcad":
                r.update({"seed": it["seed"], "capture_sha256": it.get("capture_sha256"), "years": it.get("years")})
            T.record(rid, r)
            n += 1
            T.item_s.append(r.get("transform_s", 0) + r.get("validate_s", 0))
            T.transform_s.append(r.get("transform_s", 0))
        T.recent.append((t, n))
        T.run_done += n
        T.check_halt()

    # ---------------- progress
    def manifest_check(self):
        if now() - self.manifest.get("t", 0) < 1800:
            return
        try:
            b = urllib.request.urlopen(MANIFEST_URL, timeout=30).read()
            h = hashlib.sha256(b).hexdigest()
            if self.manifest.get("sha256") and h != self.manifest["sha256"]:
                log(f"live lexicon manifest changed {self.manifest['sha256'][:12]} -> {h[:12]}")
                self.manifest["changed_at"] = iso()
            if h != PINNED_MANIFEST_SHA256 and self.manifest.get("live_matches_pinned", True):
                log(f"live lexicon manifest {h[:12]} differs from the pinned transform manifest {PINNED_MANIFEST_SHA256[:12]}")
            self.manifest.update({"t": now(), "sha256": h, "checked_at": iso(), "error": None,
                                  "live_matches_pinned": h == PINNED_MANIFEST_SHA256})
        except Exception as e:  # outage: check again in 5 min
            self.manifest.update({"t": now() - 1500, "error": str(e)[:200], "checked_at": iso()})

    def progress(self):
        doc = {"updated_at": iso(), "pid": os.getpid(), "workers": self.args.workers, "batch": self.args.batch,
               "nice": os.getpriority(os.PRIO_PROCESS, 0), "cli": {"path": CLI, "build": CLI_BUILD, "sha256": CLI_SHA256},
               "lexicon_manifest": {k: v for k, v in self.manifest.items() if k != "t"} | {
                   "url": MANIFEST_URL, "validate": "online, live manifest (per-worker cache under _work/schema-cache-live)",
                   "transform": "offline, pinned manifest", "pinned_sha256": PINNED_MANIFEST_SHA256,
                   "pinned_cache": PINNED_CACHE},
               "error_limit": "stop a track when errors > 0.1% of max(attempted, 1000)", "tracks": {}}
        t = now()
        for name, T in self.tracks.items():
            while T.recent and T.recent[0][0] < t - 900:
                T.recent.popleft()
            win = min(900, t - T.started)
            n15 = sum(n for _, n in T.recent)
            rate = n15 / win * 3600 if win > 60 and n15 else 0
            backlog = len(T.pending) + len(T.in_flight)
            cap = T.capture
            total = cap.get("total")
            valid = T.counts["valid"]
            skipped = {k: v for k, v in T.counts.items() if k.startswith("skipped") and v}
            finished_items = valid + T.n_errors() + sum(skipped.values())
            waiting_capture = max(0, total - (cap.get("captured") or 0)) if total else None
            s = sorted(T.item_s)
            ts = sorted(T.transform_s)
            pct = lambda a, q: round(a[min(len(a) - 1, int(q * len(a)))], 4) if a else None
            remaining_items = (max(0, total - finished_items) if total else backlog)
            eta_backlog = round(backlog / rate, 2) if rate else None
            eta_all = round(remaining_items / rate, 2) if rate and remaining_items else (0 if not remaining_items else None)
            state = ("halted" if T.halted else
                     "done" if cap.get("finished") and not backlog and not getattr(T, "waiting_dep", {}) and T.note is None else
                     "converting" if backlog else
                     (T.note.split(":")[0] if T.note else "caught_up_waiting_for_capture"))
            doc["tracks"][name] = {
                "state": state, "note": T.note,
                "converted": valid,
                "validation_errors": T.counts["invalid"], "validation_error_rows": T.error_rows,
                "transform_failures": T.counts["transform_failed"],
                "error_rate": round(T.n_errors() / max(1, T.attempted()), 6),
                "skipped": skipped,
                "waiting_for_capture": waiting_capture,
                "waiting_for_dependency": len(getattr(T, "waiting_dep", {})), "retry_later": len(T.later),
                "pending": len(T.pending), "in_flight": len(T.in_flight),
                "rate_per_hour_15min": int(rate), "rate_per_hour_run": int(T.run_done / max(1, t - T.started) * 3600),
                "per_item_s": {"transform_p50": pct(ts, .5), "transform_p95": pct(ts, .95),
                               "transform_plus_validate_p50": pct(s, .5), "transform_plus_validate_p95": pct(s, .95)},
                "eta_hours_backlog": eta_backlog, "eta_hours_all_known_items_at_current_rate": eta_all,
                "capture": cap, "halted": T.halted,
                "output": os.path.join(T.dir, "props"), "errors_file": os.path.join(T.dir, "errors.jsonl"),
            }
        n = self.net
        doc["lexicon_retries"] = {
            "note": "lexicon network failures (manifest/schema fetch 5xx, EOF, timeouts): batch requeued, not counted as errors",
            "batches_retried": n["batches_retried"], "items_requeued": n["items_requeued"], "by_track": n["by_track"],
            "batches_retried_last_hour": sum(1 for x in n["recent"] if x > t - 3600),
            "current_backoff_s": n["delay"], "backoff_until": iso(n["until"]) if n["until"] > t else None,
            "last_error": n["last_error"], "last_at": n["last_at"]}
        doc["clerk"] = {"state": "not converted (needs BCAD deed histories for linking)",
                        "capture": {k: v for k, v in (read_json(os.path.join(DATA, "clerk", "progress.json"), {}) or {}).items()
                                    if k in ("state", "days_done", "days_total", "eta_hours", "updated_at")}}
        write_json_atomic(os.path.join(OUT, "progress.json"), doc)
        return doc

    def all_done(self, doc):
        return all(v["state"] in ("done", "halted") for v in doc["tracks"].values()) and self.pi_proc is None

    def permits_publish_prep(self, doc):
        """Start publish/finalize_pi.py once when sa-permits and city-permits are both done."""
        if self.pi_proc is not None:
            code = self.pi_proc.poll()
            if code is None:
                self.pi["state"] = f"building ({int(now() - self.pi['started'])} s)"
                return
            self.pi_proc = None
            ok = code == 0 and os.path.exists(os.path.join(self.pi_out, "READY.json"))
            self.pi.update({"state": "ready" if ok else "failed", "exit": code, "finished_at": iso(),
                            "report": os.path.join(self.pi_out, "READY.json" if ok else "FAILED.json")})
            log(f"permits publish prep {self.pi['state']} (exit {code}); stopped before upload")
            return
        if self.pi["state"] != "waiting_for_permit_tracks":
            return
        st = {t: doc["tracks"].get(t, {}).get("state") for t in ("sa-permits", "city-permits")}
        if any(v == "halted" for v in st.values()):
            self.pi["state"] = "blocked: a permit track halted"
            return
        if not all(v == "done" for v in st.values()):
            self.pi["tracks"] = st
            return
        os.makedirs(self.pi_out, exist_ok=True)
        cmd = [sys.executable, "-I", os.path.join(ROOT, "publish", "finalize_pi.py"), "--out", self.pi_out,
               "--published", os.path.join(WORK, "publish", "published-pi", "rebuilt"),
               "sa-permits=" + os.path.join(OUT, "sa-permits", "props"),
               "city-permits=" + os.path.join(OUT, "city-permits", "props")]
        py = os.path.join(DATA, "venv", "bin", "python3")   # pyarrow is not needed, but keep one interpreter
        cmd[0] = py if os.path.exists(py) else cmd[0]
        self.pi_proc = subprocess.Popen(cmd, stdout=open(os.path.join(self.pi_out, "finalize.log"), "a"),
                                        stderr=subprocess.STDOUT)
        self.pi.update({"state": "building", "started": now(), "started_at": iso(), "pid": self.pi_proc.pid})
        log(f"permits publish prep started pid {self.pi_proc.pid}: {' '.join(cmd)}")

    # ---------------- loop
    def run(self):
        for name in self.tracks:
            shutil.rmtree(os.path.join(OUT, "_stage.noindex", name), ignore_errors=True)
        log(f"start pid {os.getpid()} workers {self.args.workers} batch {self.args.batch} tracks {list(self.tracks)}")
        futs = {}
        last_disc = last_prog = 0
        with cf.ProcessPoolExecutor(max_workers=self.args.workers) as ex:
            while not self.stop:
                if now() - last_disc > 15:
                    self.discover()
                    last_disc = now()
                while len(futs) < self.args.workers + 2:
                    T, items = self.next_batch()
                    if not T:
                        break
                    stage = os.path.join(OUT, "_stage.noindex", T.name, f"b{os.getpid()}-{self.batch_seq}")
                    futs[ex.submit(process_batch, T.name, items, stage)] = (T, items)
                if futs:
                    done, _ = cf.wait(list(futs), timeout=5, return_when=cf.FIRST_COMPLETED)
                    for f in done:
                        T, items = futs.pop(f)
                        try:
                            self.finish(T, items, f.result())
                        except Exception as e:
                            log(f"{T.name}: batch crashed {e!r}; requeued")
                            for it in items:
                                T.in_flight.discard(it["id"])
                                T.pending[it["id"]] = it
                            T.retry_after = now() + 120
                else:
                    time.sleep(5)
                if now() - last_prog > 60:
                    self.manifest_check()
                    doc = self.progress()
                    self.permits_publish_prep(doc)
                    doc["permits_publish"] = {k: v for k, v in self.pi.items() if k != "started"} | {
                        "output": self.pi_out, "stops_before": "upload (stage 2), Atlas PR, IPNS, Persist",
                        "checklist": os.path.join(ROOT, "..", "docs", "permits-publish.md")}
                    write_json_atomic(os.path.join(OUT, "progress.json"), doc)
                    last_prog = now()
                    if self.args.exit_when_done and self.all_done(doc) and not futs:
                        log("every track done or halted; exiting")
                        break
            # Stopping: record the batches still in flight (their ZIPs are written) before exiting.
            for f in list(futs):
                T, items = futs.pop(f)
                try:
                    self.finish(T, items, f.result(timeout=600))
                except Exception as e:
                    log(f"{T.name}: in-flight batch lost at stop {e!r}; redone on restart")
        self.progress()
        log("stopped")


def main():
    global LOG
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--workers", type=int, default=6)
    r.add_argument("--batch", type=int, default=100)
    r.add_argument("--tracks", default=",".join(TRACKS))
    r.add_argument("--exit-when-done", action="store_true")
    a = ap.parse_args()
    a.tracks = [t for t in a.tracks.split(",") if t]
    if a.workers > (os.cpu_count() or 8):
        sys.exit("at most one worker per core")
    os.makedirs(OUT, exist_ok=True)
    if sha256_file(CLI) != CLI_SHA256:
        sys.exit("elephant-cli binary is not build 94db3af")
    lock = os.path.join(OUT, "runner.lock")
    old = read_json(lock, {})
    if old.get("pid") and pid_alive(old["pid"]) and old["pid"] != os.getpid():
        sys.exit(f"runner already running: pid {old['pid']}")
    write_json_atomic(lock, {"pid": os.getpid(), "started_at": iso(), "argv": sys.argv})
    LOG = open(os.path.join(OUT, "runner.log"), "a")
    if "bcad" in a.tracks and not os.path.exists(LEVYDB):
        sys.exit(f"{LEVYDB} missing: build it from levy.jsonl.gz first")
    missing = pin_cache()
    if missing:
        sys.exit(f"pinned schema cache lacks {len(missing)} schemas of the pinned manifest")
    shutil.rmtree(LIVE_CACHE_ROOT, ignore_errors=True)
    R = Runner(a)
    def on_sig(s, f):
        R.stop = True
    signal.signal(signal.SIGTERM, on_sig)
    signal.signal(signal.SIGINT, on_sig)
    R.run()


if __name__ == "__main__":
    main()
