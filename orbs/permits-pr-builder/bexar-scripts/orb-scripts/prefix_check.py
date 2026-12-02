import json, os, random, sys
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/publish")); import merge_pi as M
H=os.path.expanduser("~"); G=f"{H}/bexar-data/converted3/publish/property_improvement/group"; P=f"{H}/bexar-data/converted3/_work/publish/published-pi188/props"
ext = [f for f in os.listdir(G) if os.path.exists(os.path.join(P, f)) and not os.path.samefile(os.path.join(G, f), os.path.join(P, f))] if True else []
random.seed(5); bad = 0
for f in random.sample(ext, min(300, len(ext))):
    a, b = M.read_prop(os.path.join(P, f)), M.read_prop(os.path.join(G, f))
    pa, pb = M.permits_of(a), M.permits_of(b)
    same_seed = all(a[k] == b[k] for k in ("parcel.json", "address.json", "property.json"))
    if not (same_seed and pb[:len(pa)] == pa and len(pb) > len(pa)): bad += 1
print("extended (not hard links)", len(ext), "checked", min(300, len(ext)), "bad", bad)
