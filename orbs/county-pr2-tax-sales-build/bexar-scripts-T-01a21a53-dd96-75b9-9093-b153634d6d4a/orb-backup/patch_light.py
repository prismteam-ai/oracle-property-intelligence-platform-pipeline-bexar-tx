"""2026-11-27 (approved): BCAD light years 2021-2025 for County PR #2. Applied after patch_code.py.
  transforms/bcad.scripts.zip + transforms/bcad/data_extractor.js = bcad-transform/ (three-way merge of the capture
    project's extractor, which reads rate_<year> + RollHistory and Tax Office codes, with this converter's approved
    name fixes, plus levy_text support in taxOfficeCodes())
  runner/convert.py: each light-mode capture gets taxoffice_levy {source_http_request, page_sha256, levy_text} from
    _work/levy.sqlite (built from the laptop's levy.jsonl.gz); the ledger line records the levy state, page and sha256.
usage: patch_light.py <bexar-convert dir>
"""
import os, shutil, stat, sys, zipfile

B = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "bcad-transform")


def edit(rel, pairs):
    p = os.path.join(B, rel)
    os.chmod(p, os.stat(p).st_mode | stat.S_IWUSR)
    s = open(p).read()
    for a, b in pairs:
        if b in s:
            continue
        if s.count(a) != 1:
            sys.exit(f"{rel}: anchor not found once: {a[:70]!r}")
        s = s.replace(a, b)
    open(p, "w").write(s)


OLD_SEED = '''    inz = src
    extra = {}
    if item["seed"] == "published":
        p = pub(rid)
        if str(p["parcel"]["parcel_identifier"]) != rid:
            raise RuntimeError(f"published seed names parcel {p['parcel']['parcel_identifier']}")
        inz = os.path.join(stage, f"{rid}.in.zip")
        with zipfile.ZipFile(src) as s, zipfile.ZipFile(inz, "w", zipfile.ZIP_DEFLATED) as z:
            for n in s.namelist():
                if n == "parcel.json":
                    z.writestr(n, json.dumps(p["parcel"]))
                elif n == "address.json":
                    z.writestr(n, json.dumps(p["address"]))
                else:
                    z.writestr(n, s.read(n))
        extra["published_property_cid"] = p["property_cid"]
'''
NEW_SEED = '''    extra = {}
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
'''
LEVY_FN = '''_levy = None


def levy(rid):
    """The Tax Office levy text of one account (from the laptop's levy.jsonl.gz), or None."""
    global _levy
    if _levy is None:
        _levy = sqlite3.connect(f"file:{LEVYDB}?mode=ro", uri=True, check_same_thread=False)
    r = _levy.execute("SELECT source_http_request, page, page_sha256, levy_text FROM levy WHERE id=?", (rid,)).fetchone()
    return None if not r else {"source_http_request": json.loads(r[0]), "page": r[1], "page_sha256": r[2], "levy_text": r[3]}


def transform_bcad(item, stage):'''

edit("runner/convert.py", [
    ('PUBDB = os.path.join(WORK, "published.sqlite")\n',
     'PUBDB = os.path.join(WORK, "published.sqlite")\n'
     'LEVYDB = os.path.join(WORK, "levy.sqlite")  # levy(id, source_http_request, page, page_sha256, levy_text)\n'),
    ('def transform_bcad(item, stage):', LEVY_FN),
    (OLD_SEED, NEW_SEED),
    ('''    unzip_data(outz, d)
    if inz != src:
        os.remove(inz)
    os.remove(outz)
    extra["files"] = len(os.listdir(d))''', '''    unzip_data(outz, d)
    os.remove(inz)
    os.remove(outz)
    extra["files"] = len(os.listdir(d))'''),
    ('    missing = pin_cache()\n',
     '    if "bcad" in a.tracks and not os.path.exists(LEVYDB):\n'
     '        sys.exit(f"{LEVYDB} missing: build it from levy.jsonl.gz first")\n'
     '    missing = pin_cache()\n'),
])

ZT = (1980, 1, 1, 0, 0, 0)
zp = os.path.join(B, "transforms", "bcad.scripts.zip")
if os.path.exists(zp):
    os.chmod(zp, 0o644)
with zipfile.ZipFile(zp + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
    for n in ("ownerMapping.js", "structureMapping.js", "layoutMapping.js", "utilityMapping.js", "data_extractor.js"):
        z.writestr(zipfile.ZipInfo(n, ZT), open(os.path.join(SRC, n), "rb").read(), compress_type=zipfile.ZIP_DEFLATED)
os.replace(zp + ".tmp", zp)
t = os.path.join(B, "transforms", "bcad", "data_extractor.js")
os.chmod(t, 0o644)
shutil.copy(os.path.join(SRC, "data_extractor.js"), t)
print("patched light years", B)
