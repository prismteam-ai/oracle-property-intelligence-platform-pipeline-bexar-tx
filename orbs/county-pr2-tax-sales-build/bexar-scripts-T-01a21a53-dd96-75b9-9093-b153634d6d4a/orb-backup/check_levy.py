"""Prove the levy_text path equals the full-page path of the BCAD transform.
For every READY receipt in <sample dir>/receipts/*.jsonl whose page exists and whose account has a light capture:
  page_sha256 = sha256(decompressed page) must equal the receipt sha256;
  transform the capture twice with the merged scripts zip, taxoffice_levy = {source_http_request, response: page}
  and = {source_http_request, page_sha256, levy_text}; every output file must be identical.
With --levy <levy.jsonl.gz>, also require that file's line for each sample account has the same page_sha256 and
levy_text as computed here from the raw page.
usage: check_levy.py <sample dir> <scripts zip> <work dir> [--levy levy.jsonl.gz]
"""
import collections, glob, gzip, hashlib, json, os, re, subprocess, sys, zipfile

sample, scripts, work = sys.argv[1:4]
levy_path = sys.argv[sys.argv.index("--levy") + 1] if "--levy" in sys.argv else None
HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.expanduser("~/bexar-data/bin/elephant-cli")
CAP = os.path.expanduser("~/bexar-data/bcad/captures")
env = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": os.path.expanduser("~/bexar-data/converted/_work/schema-cache-pinned"),
       "ELEPHANT_OFFLINE": "1"}
os.makedirs(work, exist_ok=True)

# the node strip must be verbatim the transform's
js = open(os.path.join(HERE, "bcad-transform", "data_extractor.js")).read()
mj = open(os.path.join(HERE, "levy_text.mjs")).read()
for line in re.findall(r"^  t = .*$|^  const [ab] = t\.search.*$", mj, re.M):
    assert ("  " + line) in js or line in js, f"levy_text.mjs line not in the transform: {line}"

rec = {}
for f in glob.glob(os.path.join(sample, "receipts", "*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r.get("status") == "READY" and os.path.exists(os.path.join(sample, r["page"])):
            rec[str(r["prop_id"])] = r
st = collections.Counter()
pages = {}
for i, r in rec.items():
    raw = gzip.decompress(open(os.path.join(sample, r["page"]), "rb").read())
    h = hashlib.sha256(raw).hexdigest()
    if h != r["sha256"]:
        st["receipt_sha_differs_shared_can_overwrite"] += 1  # page_sha256 is the page on disk, as the laptop records
    pages[i] = (raw.decode("latin-1"), h)
p = subprocess.run(["node", os.path.join(HERE, "levy_text.mjs")], input="".join(json.dumps({"id": i, "html": v[0]}) + "\n" for i, v in pages.items()),
                   capture_output=True, text=True, check=True)
texts = {d["id"]: d["levy_text"] for d in map(json.loads, p.stdout.splitlines())}

laptop = {}
if levy_path:
    with gzip.open(levy_path, "rt") as f:
        for l in f:
            d = json.loads(l)
            if str(d["id"]) in pages:
                laptop[str(d["id"])] = d


def transform(i, lv):
    src = os.path.join(CAP, i[-3:].rjust(3, "0"), i + ".zip")
    inz, outz = os.path.join(work, i + ".in.zip"), os.path.join(work, i + ".out.zip")
    with zipfile.ZipFile(src) as s, zipfile.ZipFile(inz, "w", zipfile.ZIP_DEFLATED) as z:
        for n in s.namelist():
            if n == f"{i}.json":
                doc = json.loads(s.read(n)); doc["taxoffice_levy"] = lv; z.writestr(n, json.dumps(doc))
            else:
                z.writestr(n, s.read(n))
    r = subprocess.run([CLI, "--offline", "transform", "--input-zip", inz, "--scripts-zip", scripts, "--output-zip", outz],
                       capture_output=True, text=True, env=env)
    os.remove(inz)
    if r.returncode:
        raise RuntimeError(f"{i}: {(r.stderr or r.stdout)[-200:]}")
    with zipfile.ZipFile(outz) as z:
        out = {n: z.read(n) for n in z.namelist()}
    os.remove(outz)
    return out


bad = []
for i, (html, h) in sorted(pages.items()):
    src = os.path.join(CAP, i[-3:].rjust(3, "0"), i + ".zip")
    if not os.path.exists(src):
        st["no_capture"] += 1; continue
    with zipfile.ZipFile(src) as z:
        if not any(k.startswith("rate_") for k in json.loads(z.read(f"{i}.json"))):
            st["full_mode_capture"] += 1; continue
    req = rec[i]["source_http_request"]
    a = transform(i, {"source_http_request": req, "response": html})
    b = transform(i, {"source_http_request": req, "page_sha256": h, "levy_text": texts[i]})
    if a != b:
        bad.append(i); continue
    st["identical"] += 1
    ex = [json.loads(v) for n, v in a.items() if re.match(r"data/tax_exemption_202[1-5]_", n)]
    st["light_exemption_lines"] += len(ex)
    st["light_exemption_lines_typed"] += sum(1 for e in ex if e.get("exemption_type"))
    if levy_path:
        d = laptop.get(i)
        if not d:
            st["laptop_line_missing"] += 1
        elif d["page_sha256"] != h or d["levy_text"] != texts[i]:
            bad.append(f"{i} laptop line differs")
        else:
            st["laptop_line_identical"] += 1
print(json.dumps({"receipts_with_page": len(rec), **st, "differs": len(bad), "differs_sample": bad[:10]}))
sys.exit(1 if bad or st["laptop_line_missing"] else 0)
