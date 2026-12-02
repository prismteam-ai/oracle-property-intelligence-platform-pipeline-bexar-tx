"""Exact re-link of #188 properties on retired BCAD accounts: the old account's situs (USPS-normalized street
+ zip) was unique in the old County group, is held by exactly one account in the current County group, and that
account is new (not in the old group) and claimed by no other retired account: a renumbered account."""
import collections, json, os, sys
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common"))
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"))
import atlas_index, addr_norm as A, pyarrow.parquet as pq
H = os.path.expanduser("~")
def situs(d):
    by_pid, by_key = {}, collections.defaultdict(set)
    for pid, s, z, pc in atlas_index._rows(d):
        k = (A.norm(s.split(",")[0].strip()), z); by_pid[pid] = (k, pc); by_key[k].add(pid)
    return by_pid, by_key
o_pid, o_key = situs(f"{H}/bexar-data/atlas/county-old"); n_pid, n_key = situs(f"{H}/bexar-data/atlas/county2")
T = f"{H}/bexar-data/atlas/pi188flat"
par = dict(zip(*(pq.read_table(f"{T}/parcel.parquet", columns=["property_cid", "parcel_identifier"]).column(c).to_pylist() for c in ("property_cid", "parcel_identifier"))))
rel = collections.Counter(pq.read_table(f"{T}/property_has_property_improvement.parquet", columns=["property_cid"]).column(0).to_pylist())
pi_pids = set(par.values())
st = collections.Counter(); plan = {}; claims = collections.Counter()
for pc, pid in par.items():
    if pid in n_pid: continue
    k = o_pid.get(pid, (None,))[0]
    c = n_key.get(k, set()) if k and k[0][:1].isdigit() else set()
    if not k or not k[0][:1].isdigit(): why = "no_old_situs_with_number"
    elif len(o_key[k]) != 1: why = "old_situs_shared"
    elif len(c) != 1: why = "situs_not_on_current_roll" if not c else "current_situs_shared"
    elif next(iter(c)) in o_pid: why = "situs_held_by_existing_account"
    else: why = "exact"; t = next(iter(c)); plan[pc] = t; claims[t] += 1
    st[why] += 1; st[why + "_permits"] += rel[pc]
for pc in [pc for pc, t in plan.items() if claims[t] > 1]:
    del plan[pc]; st["exact"] -= 1; st["exact_permits"] -= rel[pc]; st["target_claimed_twice"] += 1; st["target_claimed_twice_permits"] += rel[pc]
print(json.dumps(dict(sorted(st.items())), indent=0))
print("targets already in #188 PI", sum(1 for t in plan.values() if t in pi_pids))
json.dump({pc: {"old_pid": par[pc], "new_pid": t, "new_property_cid": n_pid[t][1], "situs": list(o_pid[par[pc]][0])} for pc, t in plan.items()},
          open(f"{H}/bexar-data/converted3/_work/orphan-relink.json", "w"), indent=0)
for pc, t in list(plan.items())[:10]: print(par[pc], "->", t, o_pid[par[pc]][0])
