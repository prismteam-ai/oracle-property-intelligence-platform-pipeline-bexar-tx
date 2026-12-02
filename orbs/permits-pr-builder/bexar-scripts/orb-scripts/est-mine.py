# Estimate of the new rules with lib/addr_norm.py against the v1 unlinked.jsonl (unmatched rows only).
import collections, json, os, sys
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/lib"))
from addr_norm import norm, bare, has_suffix
W = os.path.expanduser("~/bexar-in/permits2/x/bexar-data/converted/_work/sa-permits")
nz, nk, bz = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
for l in open(f"{W}/situs.tsv"):
    k, z, pid, _ = l.rstrip("\n").split("\t")
    nz[(norm(k), z)].add(pid); nk[norm(k)].add(pid); bz[(bare(k), z)].add(pid)
c = collections.Counter()
for l in open(os.path.expanduser("~/bexar-data/converted/_work/sa-permits/unlinked.jsonl")):
    r = json.loads(l)
    if r["reason"] != "unmatched": c["skip:" + r["reason"]] += 1; continue
    k, z = norm(r["key"]), r["zip"]
    m = nz.get((k, z)) if z else nk.get(k)
    if m and len(m) == 1: c["norm:" + ("street+zip" if z else "street-unique-no-zip")] += 1; continue
    if m: c["ambiguous-normalized"] += 1; continue
    if z and len(nk.get(k, ())) == 1: c["(not applied) norm zip-mismatch unique"] += 1
    if not z: c["unmatched no zip"] += 1; continue
    b = bz.get((bare(r["key"]), z))
    if b and len(b) == 1: c["bare+zip:" + ("permit-had-suffix" if has_suffix(r["key"]) else "permit-no-suffix")] += 1
    elif b: c["ambiguous-bare"] += 1
    else: c["still unmatched"] += 1
print(json.dumps(c, indent=1))
