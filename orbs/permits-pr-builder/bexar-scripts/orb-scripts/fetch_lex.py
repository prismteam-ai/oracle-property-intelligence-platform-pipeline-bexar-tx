"""Fetch every schema of a manifest from a gateway into <out>, keep only files whose raw CIDv1 equals the name.
usage: fetch_lex.py <manifest.json> <out-dir>"""
import base64, hashlib, json, os, sys, urllib.request, time
man, out = sys.argv[1:3]
def cid(b): return "b" + base64.b32encode(bytes([1, 0x55, 0x12, 0x20]) + hashlib.sha256(b).digest()).decode().lower().rstrip("=")
want = {v["ipfsCid"] for v in json.load(open(man)).values()}
bad = []
for c in sorted(want):
    p = os.path.join(out, c + ".json")
    if os.path.exists(p) and cid(open(p, "rb").read()) == c: continue
    for g in ("https://ipfs.filebase.io", "https://gateway.pinata.cloud"):
        try:
            b = urllib.request.urlopen(f"{g}/ipfs/{c}", timeout=30).read()
            if cid(b) == c: open(p, "wb").write(b); break
        except Exception: time.sleep(1)
    else: bad.append(c)
print(json.dumps({"want": len(want), "missing": bad}))
