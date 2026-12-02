import json, os, sys, collections
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/publish"))
os.environ.setdefault("BEXAR_SCHEMA_CACHE", os.path.expanduser("~/bexar-data/converted/_work/schema-cache-latest"))
exec(open(os.path.expanduser("~/workspace/.amp/in/orb-backup/units_check2.py")).read().split("st = collections.Counter()")[0])
kinds = collections.Counter(); srcs = collections.Counter(); ex = []
for unit, n, src in copies:
    a, b = recs(unit).get(str(n), []), recs(src).get(str(n), [])
    if len(a) == 1 and len(b) == 1: continue
    ca, cb = {merge_pi.cid(x) for x in a}, {merge_pi.cid(x) for x in b}
    k = ("unit_in_source" if ca <= cb else "differs", len(zips[unit]), len(zips[src]), len(ca), len(cb))
    kinds[k] += 1; srcs[src] += 1
    if len(ex) < 3: ex.append((unit, n, src, [json.dumps(x, sort_keys=True)[:230] for x in b]))
print(kinds); print(srcs.most_common(10)); [print(e) for e in ex]
