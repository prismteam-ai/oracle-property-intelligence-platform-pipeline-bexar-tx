"""Compare two capture sets account by account: every file inside each ZIP byte for byte, and
the receipts' content fields (timing fields and ZIP hashes/sizes are excluded: ZIP bytes carry
timestamps). Usage: compare_captures.py <dir-a> <receipts-a> <dir-b> <receipts-b> [--ids file]
A receipts argument is receipts.json (list) or receipts.jsonl."""
import json, os, sys, zipfile

def zips(d):
    out = {}
    for root, _, fs in os.walk(d):
        for f in fs:
            if f.endswith(".zip"):
                out[f[:-4]] = os.path.join(root, f)
    return out

def receipts(p):
    t = open(p).read().strip()
    rs = json.loads(t) if t.startswith("[") else [json.loads(l) for l in t.splitlines()]
    return {r["request_identifier"]: r for r in rs}

def content(r):
    keep = {k: v for k, v in r.items() if k not in ("seconds", "at", "sha256", "bytes", "exit")}
    keep["flows"] = [{k: v for k, v in f.items() if k not in ("seconds", "error")} for f in r.get("flows", [])]
    return keep

a, ra, b, rb = sys.argv[1:5]
ids = set(open(sys.argv[sys.argv.index("--ids") + 1]).read().split()) if "--ids" in sys.argv else None
za, zb, RA, RB = zips(a), zips(b), receipts(ra), receipts(rb)
common = sorted((set(za) & set(zb)) if ids is None else (ids & set(za) & set(zb)))
files_same = files_diff = rec_same = 0
diffs = []
for rid in common:
    A, Bz = zipfile.ZipFile(za[rid]), zipfile.ZipFile(zb[rid])
    if sorted(A.namelist()) != sorted(Bz.namelist()):
        diffs.append((rid, "file list", sorted(A.namelist()), sorted(Bz.namelist())))
        files_diff += 1
        continue
    bad = [n for n in A.namelist() if A.read(n) != Bz.read(n)]
    if bad:
        files_diff += 1
        diffs.append((rid, "bytes differ", bad))
    else:
        files_same += 1
    if rid in RA and rid in RB:
        if content(RA[rid]) == content(RB[rid]):
            rec_same += 1
        else:
            diffs.append((rid, "receipt", content(RA[rid]), content(RB[rid])))
only = (set(za) ^ set(zb)) if ids is None else set()
print(json.dumps({"compared": len(common), "files_identical": files_same, "files_differ": files_diff,
                  "receipts_identical": rec_same, "only_in_one": sorted(only)[:10], "examples": [str(d)[:400] for d in diffs[:5]]}, indent=1))
