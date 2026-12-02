"""Look up COSA ParcelKey -> BCADParcelID in the public 311_OneView COSA Parcel layer, 200 keys per GET,
sequential with a 1 s pause; one receipt line per request; stops on any non-200, ArcGIS error or block page.
Usage: fetch_parcelkeys.py <keys.txt> <out.jsonl> <receipts.jsonl>"""
import hashlib, json, sys, time, urllib.parse, urllib.request

keys, out, rec = sys.argv[1:4]
U = "https://qagis1.sanantonio.gov/arcgis/rest/services/311/311_OneView/MapServer/2/query"
ks = [l.strip() for l in open(keys) if l.strip()]
with open(out, "w") as fo, open(rec, "w") as fr:
    for i in range(0, len(ks), 200):
        q = {"where": f"ParcelKey IN ({','.join(ks[i:i + 200])})", "returnGeometry": "false", "f": "json",
             "outFields": "ParcelKey,BCADParcelID,BCADSitusAddress,BCADOwner,BCADLegalDescription,NCB,Block,Lot"}
        url = U + "?" + urllib.parse.urlencode(q)
        t = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                code, body = r.status, r.read()
        except Exception as e:  # noqa: BLE001
            fr.write(json.dumps({"i": i, "error": str(e)[:200]}) + "\n"); sys.exit(f"stopped at batch {i}: {e}")
        fr.write(json.dumps({"i": i, "status": code, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                             "secs": round(time.time() - t, 2), "url": url[:200]}) + "\n"); fr.flush()
        d = json.loads(body)
        if code != 200 or "error" in d or "features" not in d:
            sys.exit(f"stopped at batch {i}: {str(d)[:200]}")
        for f in d["features"]:
            fo.write(json.dumps(f["attributes"]) + "\n")
        time.sleep(1)
print("done", len(ks))
