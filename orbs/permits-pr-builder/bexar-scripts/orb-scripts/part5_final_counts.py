"""Part 5 per-source counts from the finalized tables (new permits = cids not in #202's table)."""
import gzip, json, os, collections, pyarrow.parquet as pq
H = os.path.expanduser("~"); N = 752257
T5 = f"{H}/bexar-data/converted6/publish/pi-pr5/tables"; T4 = f"{H}/bexar-data/converted5/publish/pi-pr4/tables"
P = f"{H}/bexar-in/part5"; W = f"{H}/bexar-data/converted6/_work"
old = set(pq.read_table(f"{T4}/property_improvement/part-00000.parquet", columns=["cid"]).column(0).to_pylist())
grp = set(pq.read_table(f"{T4}/parcel/part-00000.parquet", columns=["parcel_identifier"]).column(0).to_pylist())
pc = pq.read_table(f"{T5}/parcel/part-00000.parquet", columns=["parcel_identifier", "property_cid"]).to_pydict()
c2p = dict(zip(pc["property_cid"], pc["parcel_identifier"]))
pi = pq.read_table(f"{T5}/property_improvement/part-00000.parquet",
                   columns=["cid", "property_cid", "permit_number", "request_identifier", "source_http_request"]).to_pydict()
sa_rule = {json.loads(l)["ap_number"]: json.loads(l)["rule"] for l in open(f"{W}/links-part5-sa.jsonl")}
for1 = {json.loads(l)["property_improvement"]["permit_number"] for l in open(f"{P}/candidate-afc2abf4/bexar-candidate-fair-oaks-ranch.jsonl")}
NAME = {"sa-legacy-relink-demo": "SA legacy retired/split-ID relink", "sa-legacy-cosa-point-pip": "SA legacy geometry bridge", "sa-legacy-relink-legacy": "SA legacy retired/split-ID relink",
        "sa-legacy-token-range": "SA legacy token + number range"}
ORDER = ["SA legacy geometry bridge", "Fair Oaks Ranch pass 1", "SA legacy retired/split-ID relink", "TGR GCD wells", "RRC W-1 wells",
         "TCEQ PST", "SWQ stormwater", "Leon Valley reports", "SA Demo_Permits relink", "SA legacy token + number range",
         "Fair Oaks Ranch pass 2", "BuildSA"]


def src(n, rid, req):
    u = json.loads(req)["url"] if isinstance(req, str) else req["url"]
    h = u.split("/")[2]
    if "aca-prod.accela.com" in h: return "BuildSA"
    if "fairoaksranch" in h: return "Fair Oaks Ranch pass 1" if n in for1 else "Fair Oaks Ranch pass 2"
    if "tceq" in h: return "TCEQ PST"
    if "rrc.texas.gov" in h: return "RRC W-1 wells"
    if "halff" in h: return "TGR GCD wells"
    if "maps.bexar.org" in h: return "SWQ stormwater"
    if "leonvalley" in h or "web.archive.org" in h: return "Leon Valley reports"
    if "Demo_Permits" in u: return "SA Demo_Permits relink"
    if n in sa_rule: return NAME[sa_rule[n]]
    return "other:" + h


perm = collections.Counter(); props = collections.defaultdict(set)
for c, p, n, rid, req in zip(pi["cid"], pi["property_cid"], pi["permit_number"], pi["request_identifier"], pi["source_http_request"]):
    if c in old: continue
    s = src(n, rid, req); perm[s] += 1; props[s].add(c2p[p])
seen = set(); tot = collections.Counter()
print("| source | permits | properties | first-permit | new |")
for s in ORDER + sorted(k for k in perm if k not in ORDER):
    if s not in perm: continue
    fp = props[s] - grp; new = fp - seen; seen |= fp
    print(f"| {s} | {perm[s]:,} | {len(props[s]):,} | {len(fp):,} | {len(new):,} |")
    tot["permits"] += perm[s]
allp = set().union(*props.values())
print("total permits", tot["permits"], "properties", len(allp), "first-permit", len(seen), "extended", len(allp & grp))
print(f"before {len(grp)} {len(grp)/N*100:.2f}%  after {len(c2p)} {len(c2p)/N*100:.2f}%  +{len(seen)/N*100:.2f} pts")
