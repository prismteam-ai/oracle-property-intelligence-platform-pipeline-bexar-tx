"""Strict TIGER variant: the whole uncertainty box (range position +-DF, offsets 8..40 m) must sit in one parcel."""
import sys, os, json, random, collections, numpy as np, shapely
sys.argv = ["x", "/tmp/tdiag", "15"]
exec(open(os.path.dirname(os.path.abspath(__file__)) + "/tiger_core.py").read())
DF = float(os.environ.get("DF", "0.15"))
def strict(s, z, n):
    if n is None or not z: return None
    cands = [c for c in SEG.get((s, z), ()) if min(c[3], c[4]) <= n <= max(c[3], c[4]) and c[3] % 2 == c[4] % 2 == n % 2]
    if not cands: return None
    got = set()
    for v, coords, side, f, t in cands:
        fr = 0.5 if f == t else (n - f) / (t - f)
        for dfr in (-DF, 0, DF):
            q = min(1, max(0, fr + dfr)); nn = f + q * (t - f)
            for off in (8, 20, 40):
                global OFFSET_M; OFFSET_M = off
                p = interp(coords, side, f, t, nn) if f != t else interp(coords, side, f, t, f)
                got.add(parcel_at(*p) if p else None)
                if len(got) > 1 or None in got: return None
    return got.pop() if len(got) == 1 else None
rng = random.Random(188); c = collections.Counter(); out = sys.argv[1] if False else None
for l in open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl"):
    if rng.random() >= 0.10: continue
    r = json.loads(l); tk = r["key"].split(" ", 1)
    if len(tk) < 2: continue
    p = strict(street_key(tk[1]), r["zip"], num(tk[0])); c["n"] += 1
    if p is not None: c["same" if p == r["pid"] else "diff"] += 1
print("DF", DF, "holdout", dict(c), "precision", round(c["same"] / max(1, c["same"] + c["diff"]), 4), flush=True)
import gzip
tok = {x.strip() for x in open(f"{H}/bexar-data/tiger/in/sa-legacy-token-matched-ap.txt") if x.strip()}
L = []
for r in map(json.loads, gzip.open(f"{H}/bexar-data/tiger/in/sa-legacy-unmatched.jsonl.gz", "rt")):
    if r["token_matched"] or r["ap_number"] in tok: continue
    s = street_key(" ".join(x for x in (r["predir"], r["street_name"], r["suffix"], r["postdir"]) if x))
    p = strict(s, r["zip"], num(r["house_number"]))
    if p is not None: L.append({"ap_number": r["ap_number"], "bcad_prop_id": p, "address": r["street_key_raw"], "zip": r["zip"]})
json.dump(L, open(f"{H}/bexar-data/tiger/strict-{DF}.json", "w"))
print("unmatched placed", len(L), "props", len({x["bcad_prop_id"] for x in L}))
