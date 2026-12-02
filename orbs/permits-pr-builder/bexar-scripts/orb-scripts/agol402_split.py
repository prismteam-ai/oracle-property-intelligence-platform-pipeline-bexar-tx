"""Rebuild alt.py's 621 permits / 402 properties (COSA AGOL class A outside county7) with their PropIDs, and split them for the
County refresh: in county7 now / HGO accounts 633905, 1237742 / 2027-only (>=1,400,000) / retired (<1,400,000). usage: <agol pages dir>"""
import collections, glob, json, os, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); S = f"{H}/workspace/.amp/in/orb-backup"; AG = sys.argv[1]
sys.path.insert(0, f"{S}/cosa-share"); import addr_norm
src = open(f"{S}/cosa-out/alt.py").read()
for name in ("DIRS", "toks", "same", "CITIES", "city"):  # reuse alt.py's address rules unchanged
    pass
pre = src.split("L=set(")[0].replace("sys.path.insert(0,'cosa-run/lib'); import addr_norm", "")
exec(pre)
L = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
pts = {}
for l in open(f"{S}/cosa-out/pts.jsonl"): r = json.loads(l); pts[(r["x"], r["y"])] = r
ag = collections.defaultdict(list)
for f in glob.glob(f"{AG}/*.json"):
    for x in json.load(open(f))["features"]: ag[(x["attributes"]["Permit_Number"] or "").strip()].append(x["attributes"])
c = collections.Counter(); rows = []
for l in open(f"{S}/cosa-share/buildsa_still_unlinked.jsonl"):
    u = json.loads(l); n = u["permit_number"]
    if n not in ag: continue
    pp = {(a["X_COORD"], a["Y_COORD"]) for a in ag[n]}
    hits = [tuple(sorted({q["PropID"] for q in pts[p]["parcels"] if q["PropID"] and not q["PropID"].startswith("-")})) for p in pp]
    if any(len(h) != 1 for h in hits) or len(set(hits)) != 1: continue
    pid = hits[0][0]
    if pid in L: continue
    sit = [s for s in (toks(city(q["Situs"])) for p in pp for q in pts[p]["parcels"]) if s]
    bk = toks(u["key"])
    ok = bk and any(same(bk, s) for s in sit) and all(any(same(toks(a["Address"]), s) for s in sit) for a in ag[n])
    c["ok" if ok else "addr_fail"] += 1
    if ok: rows.append({"permit_number": n, "pid": pid, "printed": u["key"], "zip": u.get("zip"), "situs": sorted({q["Situs"] for p in pp for q in pts[p]["parcels"]})})
miss = {}
for line in open(f"{H}/bexar-in/next/bcad-parcels/share/bcad_active_missing_from_county7.tsv").readlines()[1:]:
    p, fl, _ = line.rstrip("\n").split("\t"); miss[p] = fl
HGO = {"633905", "1237742"}
def cls(p):
    if p in L: return "in_county7_now"
    if p in HGO: return "hgo_account"
    if p not in miss: return "other_not_in_bcad_missing_list"
    return "2027_only" if int(p) >= 1400000 else "retired"
out = collections.defaultdict(lambda: [set(), 0])
for r in rows: k = cls(r["pid"]); r["set"] = k; out[k][0].add(r["pid"]); out[k][1] += 1
print(dict(c), "props", len({r["pid"] for r in rows}))
print({k: {"properties": len(v[0]), "permits": v[1]} for k, v in out.items()})
with open(f"{H}/bexar-in/next/bcad-parcels/agol402_split.jsonl", "w") as f:
    for r in rows: f.write(json.dumps(r) + "\n")
