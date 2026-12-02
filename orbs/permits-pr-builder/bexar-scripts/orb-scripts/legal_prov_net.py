"""SA legal relink net over #249, Oracle ruling 2026-12-02 (T-afc2abf4):
- published = SA legacy publications only (source + permit number) in #202 and #249; another source's same number is a collision
  and does not block the SA link;
- precision gate: legal links vs the latest SA publication of the same permit (#249, else #202), minus permits #249 got from the part 7
  legal relink (> 2% disagreement fails); #202-only and #249-only rates are reported too;
- printed-number rule: a link whose printed house number is not the legal account's situs number is kept only when no county7
  account on the same street (directionals and ZIPs must agree when both have one) holds the printed number (the printed address stays in provenance);
- drop cross-method conflicts and pids not in county7; first permit = pid with no #249 permit, not first in another staged set.
usage: legal_prov_net.py <run dir> <sweep dir>"""
import collections, duckdb, gzip, json, os, re, sys
import pyarrow.parquet as pq
H = os.path.expanduser("~"); D, X = sys.argv[1], sys.argv[2]; N = f"{H}/bexar-in/next"
sys.path.insert(0, f"{H}/bexar-in/shardB/scripts")
from analyze import street, situs_street
links = [json.loads(l) for l in gzip.open(f"{D}/stage/links-sa-legacy-legal.jsonl.gz", "rt")]
SA = "legacypermitdataportal.sanantonio.gov"


def sa_pub(v):
    t = pq.read_table(f"{H}/bexar-data/atlas/{v}/property_improvement.parquet", columns=["permit_number", "request_identifier", "source_http_request", "property_cid"]).to_pydict()
    pr = pq.read_table(f"{H}/bexar-data/atlas/{v}/parcel.parquet", columns=["property_cid", "parcel_identifier"]).to_pydict()
    cp = dict(zip(pr["property_cid"], map(str, pr["parcel_identifier"])))
    out = collections.defaultdict(set)
    for n, r, s, pc in zip(*t.values()):
        if SA in (s or ""): out[str(n or r).strip()].add(cp.get(pc))
    return out


p202, p249 = sa_pub("pi202"), sa_pub("pi249")
legal7 = {json.loads(l)["ap_number"] for l in open(f"{N}/legal-relink-partial/run/p7/links-legal-partial.jsonl")}
perm = {r[0] for r in duckdb.connect(f"{N}/gaps2/baseline/base.duckdb", read_only=True).execute("select pid from permitted").fetchall()}
XC = {c["permit"] for c in map(json.loads, open(f"{X}/cross_method_conflicts.jsonl")) if c["ns"] == "sa"}
c7 = set(map(str, pq.read_table(f"{H}/bexar-data/atlas/county7/county_property.parquet", columns=["parcel_identifier"]).column(0).to_pylist()))
other = {"1358979", "1382625", "1382626", "1382627", "1196490", "252369", "254539", "257648",
         "355003", "355021", "355037", "355038", "355075", "358243"}
other |= {json.loads(l)["bcad_prop_id"] for l in open(f"{N}/mgo-helotes/p7/links.jsonl")}
# county7 situs index: (house number, street key) -> pids
DIRS = {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}
dirs = lambda a: {t.strip(".,") for t in (a or "").upper().split()} & DIRS
szip = {}; sdir = {}  # pid -> directionals in its situs (a different directional is a different street)
num_idx = collections.defaultdict(set); NUM = re.compile(r"^\s*([0-9]+)(?:-([0-9]+))?[A-Z]?\s")
for line in open(f"{H}/bexar-data/atlas/county7/situs.tsv"):
    a, z, p, _ = line.rstrip("\n").split("\t"); m = NUM.match(a + " "); sdir[p] = dirs(a); szip[p] = z
    if m:
        for k in situs_street(a): num_idx[(int(m.group(1)), k)].add(p)


def num_class(x):
    m = re.match(r"^\s*([0-9]+)\b", x["permit_address"]); s = NUM.match((x["bcad_situs"] or "") + " ")
    if not m: return "printed_no_number"
    n = int(m.group(1))
    if s and int(s.group(1)) <= n <= int(s.group(2) or s.group(1)): return "same_number"
    pst = street(re.sub(r"^\s*[0-9]+[A-Z]?\s+", "", x["permit_address"]).rsplit(" ", 1)[0] if re.search(r" [0-9]{5}$", x["permit_address"]) else re.sub(r"^\s*[0-9]+[A-Z]?\s+", "", x["permit_address"]))
    pd = dirs(x["permit_address"]); pz = (re.search(r" ([0-9]{5})$", x["permit_address"]) or [None, None])[1]
    holders = {h for h in set().union(*(num_idx.get((n, k), set()) for k in pst)) - {x["bcad_prop_id"]} if not (pd and sdir.get(h) and pd != sdir[h]) and not (pz and szip.get(h) and pz != szip[h])}
    return "printed_number_held_elsewhere" if holders else "printed_number_rule"


prec = {k: collections.Counter() for k in ("vs_202", "vs_249_non_legal", "vs_latest_non_legal")}; disagree = []
c = collections.Counter(); keep = []; ncls = collections.Counter(); ncls_addr = collections.Counter(); seen_probe = {}
for x in links:
    n, p = x["ap_number"], x["bcad_prop_id"]
    for k, pub in (("vs_202", p202), ("vs_249_non_legal", p249)):
        if n in pub and not (k == "vs_249_non_legal" and n in legal7):
            ok = p in pub[n]; prec[k]["same" if ok else "diff"] += 1
            if not ok and k == "vs_202": disagree.append({"permit": n, "legal_pid": p, "published_202": sorted(pub[n]), "permit_address": x["permit_address"], "bcad_situs": x["bcad_situs"]})
    if n not in legal7 and (n in p249 or n in p202):
        prec["vs_latest_non_legal"]["same" if p in (p249.get(n) or p202[n]) else "diff"] += 1
    cls = seen_probe.setdefault(x["probe_ap"], num_class(x)); ncls[cls] += 1
    if n in XC: c["cross_method_conflict"] += 1; continue
    if n in p249: c["already_sa_in_249"] += 1; continue
    if p not in c7: c["pid_not_in_county7"] += 1; continue
    if cls == "printed_number_held_elsewhere": c["printed_number_held_elsewhere"] += 1; continue
    keep.append({**x, "number_rule": cls})
for p, cls in seen_probe.items(): ncls_addr[cls] += 1
props = {x["bcad_prop_id"] for x in keep}; fp = props - perm; net = fp - other
rate = lambda k: round(prec[k]["diff"] / max(1, sum(prec[k].values())), 4)
res = {"counts": dict(c), "kept_permits": len(keep), "properties": len(props), "first_vs_249": len(fp),
       "net_first_after_other_staged": len(net), "precision": {k: dict(v) | {"disagree_rate": rate(k)} for k, v in prec.items()},
       "gate_2pct": "PASS" if rate("vs_latest_non_legal") <= 0.02 else "FAIL",
       "number_class_permit_rows": dict(ncls), "number_class_addresses": dict(ncls_addr),
       "kept_by_number_rule": dict(collections.Counter(x["number_rule"] for x in keep)),
       "kept_printed_number_rule_addresses": len({x["probe_ap"] for x in keep if x["number_rule"] == "printed_number_rule"})}
print(json.dumps(res, indent=1))
os.makedirs(f"{D}/net249", exist_ok=True)
with open(f"{D}/net249/links.jsonl", "w") as f:
    for x in keep: f.write(json.dumps({**x, "first_net": x["bcad_prop_id"] in net}) + "\n")
with open(f"{D}/net249/disagree_vs_202.jsonl", "w") as f:
    for x in disagree: f.write(json.dumps(x) + "\n")
open(f"{D}/net249/first_permit_net.txt", "w").write("\n".join(sorted(net, key=int)) + "\n")
json.dump(res, open(f"{D}/net249/summary.json", "w"), indent=1)
