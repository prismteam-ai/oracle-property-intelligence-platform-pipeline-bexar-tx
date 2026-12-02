import collections, os, sys, random
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/oracle-bexar/common"))
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"))
import atlas_index, addr_norm as A, pyarrow.parquet as pq
H = os.path.expanduser("~")
def situs(d):
    by_pid, by_key = {}, collections.defaultdict(set)
    for pid, s, z, _ in atlas_index._rows(d):
        k = (s.split(",")[0].strip(), z); by_pid[pid] = k; by_key[k].add(pid)
    return by_pid, by_key
o_pid, o_key = situs(f"{H}/bexar-data/atlas/county-old"); n_pid, n_key = situs(f"{H}/bexar-data/atlas/county2")
nn = collections.defaultdict(set)
for pid, (s, z) in n_pid.items(): nn[(A.norm(s), z)].add(pid)
par = pq.read_table(f"{H}/bexar-data/atlas/pi188flat/parcel.parquet", columns=["parcel_identifier"]).column(0).to_pylist()
ret = [p for p in par if p not in n_pid]
c = collections.Counter(); ex = []
for p in ret:
    k = o_pid.get(p)
    if not k: c["no_old"] += 1; continue
    m = nn.get((A.norm(k[0]), k[1]), set())
    c[f"norm_match_{min(len(m),2)}"] += 1
    if len(ex) < 400: ex.append((p, k, sorted(m)[:3]))
print(c)
random.seed(1)
for p, k, m in random.sample(ex, 15): print(p, k, m, [n_pid[x] for x in m])
# old-county: how many of the old county pids vanished in total, and how many new pids appeared
print("old-only", len(set(o_pid) - set(n_pid)), "new-only", len(set(n_pid) - set(o_pid)))
