"""Oracle item 2: compare every BxCoMAT 3b link with the legal relink, at permit and address level, using any portal legal that resolves
one-to-one to a PropID (before the street rule)."""
import collections, gzip, json, os, sys
H = os.path.expanduser("~"); R = f"{H}/bexar-in/next/legal-relink-partial/run"
sys.path.insert(0, f"{R}/scripts")
import importlib.util
spec = importlib.util.spec_from_file_location("an", f"{R}/scripts/analyze.py"); an = importlib.util.module_from_spec(spec); spec.loader.exec_module(an)
idx = collections.defaultdict(set)
for l in gzip.open(f"{R}/data/bcad_legal.jsonl.gz", "rt"):
    p, s = json.loads(l); k = an.norm(s) if s and s != "__ERR__" else None
    if k: idx[k].add(p)
pool = {}; by = collections.defaultdict(list)
for l in gzip.open(f"{R}/data/pool.jsonl.gz", "rt"):
    r = json.loads(l); a = (r["street_key_raw"], r["zip"]); pool[r["ap_number"]] = a; by[a].append(r["ap_number"])
res = {}  # ap -> resolved pid (one-to-one, street rule not applied)
for fn in ("raw.jsonl", "raw_full.jsonl"):
    for l in open(f"{R}/data/{fn}"):
        r = json.loads(l); legs = an.portal_legals(r); keys = {an.norm(x) for x in legs}
        if not legs or None in keys or len(keys) != 1: continue
        ps = idx.get(next(iter(keys)), set())
        if len(ps) == 1:
            p = next(iter(ps)); res[r["ap"]] = p
            if r["ap"] in pool:
                for ap in by[pool[r["ap"]]]: res.setdefault(ap, p)
net = set(open(f"{H}/bexar-data/converted10/_work/bx7/first_permit_net.txt").read().split())
xs = [json.loads(l) for l in open(f"{H}/bexar-in/next/bxcomat/corrob-v4/candidates.jsonl")]
for cls in ("3b", "a"):
    c = collections.Counter(); bad = []
    for x in xs:
        if x["class"] != cls or x["src"] != "sa-legacy": continue
        p = res.get(x["permit_number"])
        if p is None: continue
        fp = x["pid"] in net
        c["overlap"] += 1; c["overlap_first"] += fp
        if p == x["pid"]: c["same"] += 1
        else: c["diff"] += 1; c["diff_first"] += fp; bad.append((x["permit_number"], x["address"], x["pid"], p, fp))
    props = {x["pid"] for x in xs if x["class"] == cls and x["src"] == "sa-legacy" and x["permit_number"] in res}
    print(cls, dict(c), "overlap properties", len(props), "of which net-first", len(props & net), "diff:", bad[:10])
