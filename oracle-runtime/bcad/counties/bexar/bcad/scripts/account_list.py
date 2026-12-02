"""Build the complete BCAD account list from HGO's advanced search export.

One GET per neighborhood code and tax year:
  /bexar/api/property/property-search/advanced-search-zip?taxYear=<y>&neighborhoodCode=<code>
returns a JSON string: base64 of a ZIP holding results.xlsx (Property ID, Geographic ID,
Property Type, Property Address, Legal Description, Owner Name, Owner ID, DBA Name, Market
Value). Codes come from /property-search/neighborhood-types. Rows repeat 1-2x per account;
the account key is Property ID.

Each export is saved as raw/<year>/<code>.json (the response body, the receipt) and reused
on a restart. The output CSV keeps only what seeding needs (no owner names):
  request_identifier, geo_id, property_type, situs, neighborhood_code, roll_years, seed_year

Usage: account_list.py <out-dir> [--years 2026,2027] [--workers 16]
"""
import argparse, base64, collections, concurrent.futures as cf, csv, io, json, os, sys, time
import urllib.error, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET

HOST = "https://hgo.harrisgovern.com/bexar/api/property/property-search/"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def get(url, timeout=300, attempts=6):
    delay = 5
    for a in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
            if body:
                return body
            err = "empty body"
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                raise
        except Exception as e:  # timeouts, resets
            err = repr(e)
        print(f"retry {a + 1} {url} ({err}); sleeping {delay}s", file=sys.stderr, flush=True)
        time.sleep(delay)
        delay = min(delay * 2, 300)
    raise RuntimeError(f"{url}: {err}")


def xlsx_rows(xb):
    z = zipfile.ZipFile(io.BytesIO(xb))
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        ss = ["".join(t.text or "" for t in si.iter("{%s}t" % NS["m"]))
              for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS)]
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml")).find("m:sheetData", NS)
    out = []
    for row in sheet.findall("m:row", NS):
        vals = []
        for c in row.findall("m:c", NS):
            v, t = c.find("m:v", NS), c.get("t")
            if t == "inlineStr":
                vals.append("".join(x.text or "" for x in c.iter("{%s}t" % NS["m"])))
            elif v is None:
                vals.append("")
            else:
                vals.append(ss[int(v.text)] if t == "s" else v.text)
        out.append(vals)
    return out


def export_rows(body):
    zb = base64.b64decode(json.loads(body))
    z = zipfile.ZipFile(io.BytesIO(zb))
    rows = xlsx_rows(z.read(z.namelist()[0]))
    if not rows:
        return []
    hdr = rows[0]
    return [dict(zip(hdr, r + [""] * (len(hdr) - len(r)))) for r in rows[1:]]


def fetch(out, year, code):
    path = os.path.join(out, "raw", str(year), f"{code or '_blank'}.json")
    if os.path.exists(path):
        return code, json.load(open(path))["rows"], True
    url = HOST + "advanced-search-zip?" + urllib.parse.urlencode({"taxYear": year, "neighborhoodCode": code})
    t = time.time()
    body = get(url)
    rows = export_rows(body)
    tmp = path + ".tmp"
    json.dump({"url": url, "tax_year": year, "neighborhood_code": code, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "seconds": round(time.time() - t, 2), "bytes": len(body), "rows": rows}, open(tmp, "w"))
    os.replace(tmp, path)
    return code, rows, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--years", default="2026,2027")
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    years = [int(y) for y in a.years.split(",")]
    os.makedirs(a.out, exist_ok=True)
    types = os.path.join(a.out, "neighborhood-types.json")
    if not os.path.exists(types):
        open(types, "wb").write(get(HOST + "neighborhood-types"))
    codes = sorted({d["Code"].strip() for d in json.load(open(types))})
    print(f"{len(codes)} neighborhood codes", flush=True)
    accounts = {}  # Property ID -> dict
    summary = {"neighborhood_codes": len(codes), "years": {}}
    for y in years:
        os.makedirs(os.path.join(a.out, "raw", str(y)), exist_ok=True)
        t0, done, rows_total, reused = time.time(), 0, 0, 0
        ids = set()
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for code, rows, was_cached in ex.map(lambda c: fetch(a.out, y, c), codes):
                done += 1
                reused += was_cached
                rows_total += len(rows)
                for r in rows:
                    pid = (r.get("Property ID") or "").strip()
                    if not pid:
                        continue
                    ids.add(pid)
                    acc = accounts.setdefault(pid, {
                        "request_identifier": pid, "geo_id": (r.get("Geographic ID") or "").strip(),
                        "property_type": (r.get("Property Type") or "").strip(),
                        "situs": " ".join((r.get("Property Address") or "").split()),
                        "neighborhood_code": code, "roll_years": set(), "seed_year": y})
                    acc["roll_years"].add(y)
                if done % 200 == 0:
                    print(f"{y}: {done}/{len(codes)} codes, {rows_total} rows, {len(ids)} distinct, {round(time.time() - t0)}s", flush=True)
        summary["years"][y] = {"rows": rows_total, "distinct_accounts": len(ids), "codes_reused": reused,
                               "wall_s": round(time.time() - t0, 1)}
        print(json.dumps({y: summary["years"][y]}), flush=True)
    path = os.path.join(a.out, "accounts.csv")
    with open(path + ".tmp", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["request_identifier", "geo_id", "property_type", "situs", "neighborhood_code", "roll_years", "seed_year"])
        for pid in sorted(accounts, key=lambda x: int(x) if x.isdigit() else 0):
            r = accounts[pid]
            w.writerow([pid, r["geo_id"], r["property_type"], r["situs"], r["neighborhood_code"],
                        ";".join(str(y) for y in sorted(r["roll_years"])), r["seed_year"]])
    os.replace(path + ".tmp", path)
    summary["distinct_accounts"] = len(accounts)
    summary["by_property_type"] = dict(collections.Counter(r["property_type"] for r in accounts.values()))
    summary["only_in"] = {str(y): sum(1 for r in accounts.values() if r["roll_years"] == {y}) for y in years}
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
