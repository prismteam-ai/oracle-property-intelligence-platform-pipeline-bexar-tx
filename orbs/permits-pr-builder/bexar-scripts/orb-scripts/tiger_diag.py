import sys, os, json, random, collections, numpy as np, shapely
sys.argv = ["x", "/tmp/tdiag", "15"]
exec(open(os.path.dirname(os.path.abspath(__file__)) + "/tiger_core.py").read())
idx = {p: i for i, p in enumerate(pids)}
rng = random.Random(1); sample = []
for l in open(f"{H}/bexar-data/converted/_work/sa-permits/links.jsonl"):
    if rng.random() < 0.004:
        r = json.loads(l); tk = r["key"].split(" ", 1)
        if len(tk) == 2 and r["pid"] in idx: sample.append((street_key(tk[1]), r["zip"], num(tk[0]), r["pid"]))
res = collections.defaultdict(collections.Counter); dist = collections.defaultdict(list)
for s, z, n, pid in sample:
    if n is None: continue
    for v, coords, side, f, t in SEG.get((s, z), ()):
        if not (min(f, t) <= n <= max(f, t) and f % 2 == t % 2 == n % 2): continue
        for var in ("asis", "flipside", "flipdir", "both"):
            sd = side if var in ("asis", "flipdir") else ("R" if side == "L" else "L")
            ff, tt = (f, t) if var in ("asis", "flipside") else (t, f)
            p = interp(coords, sd, ff, tt, n)
            d = polys[idx[pid]].distance(shapely.Point(p)); dist[(v, var)].append(d)
            res[(v, var)]["in" if d == 0 else "out"] += 1
for k in sorted(res): print(k, dict(res[k]), "median m", round(float(np.median(dist[k])), 1))
