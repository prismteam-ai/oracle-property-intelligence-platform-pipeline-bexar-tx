"""Bexar Tax Office (ACT webdev) sample capture through Elephant CLI 2 `prepare`.

Per account, one multi-request flow with two GETs (CAN = BCAD geo_id without dashes):
  levy   reports/jurisdictiondetail.jsp?can={CAN}&ownerno=0   (levy by year + open-year breakdown)
  detail showdetail2.jsp?can={CAN}                            (current-year balance page)
The CAN is written into a per-account flow because the seed request_identifier is the BCAD
Property ID (the published Atlas seed), not the CAN.

Readiness (full page, before trimming):
  levy   'Account No.:' followed by the CAN, and the 'Tax Levy' column header
  detail 'Account Number:' with the CAN
  'Invalid account' / 'An error has occurred' -> NO_ACCOUNT (content case, no retry)
Trim: the text between '<!-- ACT: Start Content -->' and '<!-- ACT: End Content -->' plus
<title>, wrapped in a minimal document. Missing/empty container -> RETRYABLE.
input.json also carries published_property (the published County property record).
Full pages are kept gzipped under <full>/<id>/<key>.html.gz with sha256 in the receipt.

Usage: capture.py <samples.csv> <seeds-dir> <prepared-dir> <inputs-dir> <full-dir> <receipts.jsonl> <cli>
"""
import csv, gzip, hashlib, json, os, re, subprocess, sys, tempfile, time, zipfile

ACT = "https://bexar.acttax.com/act_webdev/bexar/"
START, END = "<!-- ACT: Start Content -->", "<!-- ACT: End Content -->"


def flow(can):
    return {"requests": [
        {"key": "levy", "request": {"method": "GET", "url": ACT + "reports/jurisdictiondetail.jsp",
                                    "multiValueQueryString": {"can": [can], "ownerno": ["0"]}}},
        {"key": "detail", "request": {"method": "GET", "url": ACT + "showdetail2.jsp",
                                      "multiValueQueryString": {"can": [can]}}}]}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&nbsp;", " ")


def ready(key, html, can):
    t = text(html)
    if "Invalid account" in t or "An error has occurred" in t:
        return "NO_ACCOUNT"
    if key == "levy":
        return "READY" if re.search(r"Account No\.:\s*" + can, t) and "Tax Levy" in t else "RETRYABLE"
    return "READY" if re.search(r"Account Number:\s*" + can, t) else "RETRYABLE"


def trim(html):
    i, j = html.find(START), html.find(END)
    if i < 0 or j <= i or not html[i + len(START):j].strip():
        return None
    m = re.search(r"<title>.*?</title>", html, re.S)
    title = m.group(0) if m else "<title></title>"
    return "<!doctype html><html><head>" + title + "</head><body>" + html[i:j + len(END)] + "</body></html>"


def main(samples, seeds, prepared, inputs, full, receipts, cli):
    out = open(receipts, "a")
    for s in csv.DictReader(open(samples)):
        rid, can = s["prop_id"], s["can"]
        rec = {"request_identifier": rid, "can": can, "case": s["case"], "pages": {}}
        work = tempfile.mkdtemp(prefix=f"act-{rid}-")
        seed = os.path.join(work, "seed.zip")
        with zipfile.ZipFile(seed, "w") as z:
            for f in ("parcel.json", "address.json"):
                z.write(os.path.join(seeds, rid, f), f)
        fp = os.path.join(work, "flow.json"); json.dump(flow(can), open(fp, "w"))
        pz = os.path.join(prepared, f"{rid}.zip")
        t = time.time()
        p = subprocess.run([cli, "--json", "prepare", seed, "--output-zip", pz, "--multi-request-flow-file", fp],
                           capture_output=True, text=True)
        rec["wall_s"] = round(time.time() - t, 2)
        if p.returncode != 0:
            rec["status"] = "RETRYABLE"; rec["error"] = (p.stdout + p.stderr)[-300:]
            out.write(json.dumps(rec) + "\n"); out.flush(); print(rid, rec["status"]); continue
        with zipfile.ZipFile(pz) as z:
            doc = json.loads(z.read(f"{rid}.json"))
            seedfiles = {n: z.read(n) for n in ("parcel.json", "address.json")}
        statuses = []
        os.makedirs(os.path.join(full, rid), exist_ok=True)
        for key, cap in doc.items():
            html = cap["response"]
            raw = html.encode()
            with gzip.open(os.path.join(full, rid, f"{key}.html.gz"), "wb") as g:
                g.write(raw)
            st = ready(key, html, can)
            tr = trim(html) if st == "READY" else None
            if st == "READY" and tr is None:
                st = "RETRYABLE"
            pg = {"status": st, "source_http_request": cap["source_http_request"], "bytes": len(raw), "sha256": sha(raw)}
            if tr is not None:
                cap["response"] = tr
                pg.update(trim_rule=f"{START} .. {END} + <title>", trimmed_bytes=len(tr.encode()), trimmed_sha256=sha(tr.encode()))
            rec["pages"][key] = pg; statuses.append(st)
        rec["status"] = "READY" if all(x == "READY" for x in statuses) else ("NO_ACCOUNT" if "NO_ACCOUNT" in statuses else "RETRYABLE")
        iz = os.path.join(inputs, f"{rid}.zip")
        # The published County property record rides inside input.json: scripts mode stages
        # only input.json, parcel.json and address.json.
        doc["published_property"] = json.load(open(os.path.join(seeds, rid, "property.json")))
        with zipfile.ZipFile(iz, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("input.json", json.dumps(doc))
            for n, b in seedfiles.items():
                z.writestr(n, b)
        rec["prepared_zip_sha256"] = sha(open(pz, "rb").read())
        out.write(json.dumps(rec) + "\n"); out.flush()
        print(rid, can, rec["status"], rec["wall_s"], {k: v["bytes"] for k, v in rec["pages"].items()}, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:8])
