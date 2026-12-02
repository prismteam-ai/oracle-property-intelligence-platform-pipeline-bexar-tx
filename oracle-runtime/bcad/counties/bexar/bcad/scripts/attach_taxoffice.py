"""Attach the Tax Office levy page to light-mode BCAD transform inputs.

A light-mode capture (capture_http.py --mode light) has no detail call for 2021-2025, so it
carries no exemption codes for those years. The Bexar Tax Office levy page
(jurisdictiondetail.jsp?can=<CAN>&ownerno=0, captured by the Tax Office track) lists the
exemption codes applied each year. This step adds, to each light-mode input that has a page,

  "taxoffice_levy": {"source_http_request": <the Tax Office track's recorded request>,
                     "response": "<the page HTML, as captured>"}

and the transform reads the codes from it. Inputs without a page are copied unchanged; their
light years get no exemption type (counted in the report). Full-mode inputs are copied unchanged.
The Tax Office files are only read.

Usage: attach_taxoffice.py <inputs-dir> <tax-office-dir> <out-dir> [--ids file]
  <inputs-dir>: capture or swap_seeds.py output (<...>/<id>.zip); <tax-office-dir>: holds
  receipts/*.jsonl (prop_id, status, page, source_http_request) and pages/.
"""
import collections, glob, gzip, json, os, sys, zipfile


def pages_index(tdir):
    idx = {}
    for f in sorted(glob.glob(os.path.join(tdir, "receipts", "*.jsonl"))):
        for line in open(f):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("status") == "READY" and r.get("page") and os.path.exists(os.path.join(tdir, r["page"])):
                idx[str(r["prop_id"])] = r  # later receipts win
    return idx


def attach(src_zip, out_zip, receipt, tdir):
    rid = os.path.basename(src_zip)[:-4]
    with zipfile.ZipFile(src_zip) as z:
        names = z.namelist()
        doc = json.loads(z.read(f"{rid}.json"))
        files = {n: z.read(n) for n in names if n != f"{rid}.json"}
    light = any(k.startswith("rate_") for k in doc)
    state = "full-mode" if not light else ("attached" if receipt else "no-page")
    if light and receipt:
        html = gzip.decompress(open(os.path.join(tdir, receipt["page"]), "rb").read()).decode("latin-1")
        doc["taxoffice_levy"] = {"source_http_request": receipt["source_http_request"], "response": html}
    os.makedirs(os.path.dirname(out_zip) or ".", exist_ok=True)
    tmp = out_zip + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(files):
            z.writestr(n, files[n])
        z.writestr(f"{rid}.json", json.dumps(doc, indent=2))
    os.replace(tmp, out_zip)
    return state


def main(inputs, tdir, out, ids=None):
    want = set(open(ids).read().split()) if ids else None
    idx = pages_index(tdir)
    st = collections.Counter()
    for d, _, fs in os.walk(inputs):
        for f in fs:
            if not f.endswith(".zip"):
                continue
            rid = f[:-4]
            if want is not None and rid not in want:
                continue
            st[attach(os.path.join(d, f), os.path.join(out, rid[-3:].rjust(3, "0"), f), idx.get(rid), tdir)] += 1
    print(json.dumps({"tax_office_pages_indexed": len(idx), **st}))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], a[2], a[a.index("--ids") + 1] if "--ids" in a else None)
