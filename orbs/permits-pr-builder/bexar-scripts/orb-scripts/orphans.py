"""Retired-account permits of #188: can each old account be re-linked exactly to one current account?
Exact = the old account's situs (street, zip) was unique to it in the old County group and is held by
exactly one account in the current County group, which has no other claim (one old -> one new)."""
import collections, json, os, sys
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common"))
import atlas_index, pyarrow.parquet as pq
H = os.path.expanduser("~")
old_dir = f"{H}/bexar-data/atlas/county-old"; os.makedirs(old_dir, exist_ok=True)
for t in ("address", "address_has_parcel", "parcel"):
    d = f"{old_dir}/county_{t}.parquet"
    if not os.path.exists(d): os.symlink(f"{H}/bexar-in/live/county/{t}.parquet", d)
def situs(d):
    by_pid, by_key = {}, collections.defaultdict(set)
    for pid, s, z, _ in atlas_index._rows(d):
        k = (s.split(",")[0].strip(), z); by_pid[pid] = k; by_key[k].add(pid)
    return by_pid, by_key
o_pid, o_key = situs(old_dir); n_pid, n_key = situs(f"{H}/bexar-data/atlas/county2")
T = f"{H}/bexar-data/atlas/pi188flat"
par = dict(zip(*(pq.read_table(f"{T}/parcel.parquet", columns=["property_cid", "parcel_identifier"]).column(c).to_pylist() for c in ("property_cid", "parcel_identifier"))))
rel = collections.Counter(pq.read_table(f"{T}/property_has_property_improvement.parquet", columns=["property_cid"]).column(0).to_pylist())
newset = set(n_pid)
ret = {pc: pid for pc, pid in par.items() if pid not in newset}
st = collections.Counter(); plan = {}
claims = collections.Counter()
for pc, pid in ret.items():
    k = o_pid.get(pid)
    if not k or not k[0][:1].isdigit(): why = "no_old_situs_with_number"
    elif len(o_key[k]) != 1: why = "old_situs_shared"
    elif len(n_key.get(k, ())) != 1: why = "no_unique_current_situs" if not n_key.get(k) else "current_situs_shared"
    else:
        why = "exact"; plan[pc] = next(iter(n_key[k])); claims[plan[pc]] += 1
    st[why] += 1; st[why + "_permits"] += rel[pc]
for pc in [pc for pc, t in plan.items() if claims[t] > 1]:
    del plan[pc]; st["exact"] -= 1; st["exact_permits"] -= rel[pc]; st["target_claimed_twice"] += 1; st["target_claimed_twice_permits"] += rel[pc]
tgt_in_pi = sum(1 for t in plan.values() if t in set(par.values()))
print(json.dumps(dict(st), indent=0)); print("retired properties", len(ret), "permits", sum(rel[pc] for pc in ret), "targets already in PI", tgt_in_pi)
json.dump({pc: {"old_pid": ret[pc], "new_pid": t, "situs": list(o_pid[ret[pc]])} for pc, t in plan.items()}, open(f"{H}/bexar-data/converted3/_work/orphan-relink.json", "w"), indent=0)
import random; random.seed(7)
for pc in random.sample(list(plan), 8): print(ret[pc], "->", plan[pc], o_pid[ret[pc]])
