"""Check Bexar Tax Office jurisdiction detail for CANs: is there a 2026 row, its levy, and the latest year.
Sequential, one request per --gap seconds; stops on 403/429/challenge. Saves each page gzipped (local only).
Usage: taxoffice_check.py <pid\\tcan file> <out.jsonl> <pages-dir> [gap=1.0]"""
import gzip, hashlib, html, http.client, json, os, re, ssl, sys, time

src, out, pages = sys.argv[1:4]
gap = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
os.makedirs(pages, exist_ok=True)
done = {json.loads(l)['can'] for l in open(out)} if os.path.exists(out) else set()
ctx = ssl.create_default_context()
conn = None
ROW = re.compile(r"(?<![\d,.$])(20\d\d) \$([\d,]+) (.*?)\$([\d,.]+) \$([\d,.]+)")


def get(can):
    global conn
    for attempt in range(3):
        try:
            if conn is None:
                conn = http.client.HTTPSConnection("bexar.acttax.com", context=ctx, timeout=60)
            conn.request("GET", f"/act_webdev/bexar/reports/jurisdictiondetail.jsp?can={can}&ownerno=0",
                         headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity"})
            r = conn.getresponse()
            return r.status, r.read()
        except Exception:  # noqa: BLE001
            conn = None; time.sleep(5 * (attempt + 1))
    return None, b''


with open(out, 'a') as fh:
    for line in open(src):
        pid, can = line.split()[:2]
        if can in done:
            continue
        t0 = time.time()
        st, body = get(can)
        if st in (403, 429):
            sys.exit(f"refusal {st} at {can}")
        txt = body.decode('utf-8', 'replace')
        t = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?s)<(script|style).*?</\1>', ' ', txt))).split())
        if 'captcha' in t.lower():
            sys.exit(f"challenge at {can}")
        i = t.find('Year Market Value'); j = t.find('Roll Year', i) if i >= 0 else -1
        rows = ROW.findall(t[i:j if j > 0 else i + 4000]) if i >= 0 else []
        yrs = {int(y): {"market": m, "exempt": e.strip(), "levy": lv} for y, m, e, lv, _ in rows}
        with gzip.open(f"{pages}/{can}.html.gz", 'wb') as g:
            g.write(body)
        rec = {"pid": pid, "can": can, "status": st, "error_page": 'An error has occurred' in t,
               "has_table": i >= 0, "years": sorted(yrs), "y2026": yrs.get(2026), "latest": max(yrs) if yrs else None,
               "sha256": hashlib.sha256(body).hexdigest(), "secs": round(time.time() - t0, 2), "at": round(time.time())}
        fh.write(json.dumps(rec) + '\n'); fh.flush()
        time.sleep(gap)
